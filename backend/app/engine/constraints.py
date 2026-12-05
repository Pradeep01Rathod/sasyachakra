import math
from collections import defaultdict
from typing import Any

from app.engine.helpers import get_remaining_residue_kg
from app.services.routing_service import RURAL_ROAD_TORTUOSITY_FACTOR, haversine_km

LOADING_HOURS = 0.25
UNLOADING_HOURS = 0.25
EPS = 1e-4


def compute_distance_and_travel_time(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    speed_kmph: float,
    osrm_lookup: dict[tuple[str, str], dict[str, Any]] | None = None,
    orig_id: str | None = None,
    dest_id: str | None = None,
) -> tuple[float, float, str]:
    if speed_kmph <= 0:
        raise ValueError("Travel speed must be positive")
    if osrm_lookup and orig_id and dest_id and (orig_id, dest_id) in osrm_lookup:
        entry = osrm_lookup[(orig_id, dest_id)]
        dist_km = float(entry["distance_km"])
        dur_h = max(float(entry["duration_hours"]), dist_km / speed_kmph)
        return dist_km, round(dur_h, 4), entry["distance_source"]

    straight = haversine_km(lat1, lon1, lat2, lon2)
    dist_km = round(straight * RURAL_ROAD_TORTUOSITY_FACTOR, 3)
    dur_h = dist_km / speed_kmph
    return dist_km, round(dur_h, 4), "haversine_road_factor"


def _is_finite_nonneg(value: Any) -> bool:
    try:
        v = float(value)
        return math.isfinite(v) and v >= -EPS
    except (TypeError, ValueError):
        return False


def validate_schedule(
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    trips: list[dict[str, Any]],
    weather_restricted_hours: list[int] | None = None,
    locked_reservations: list[dict[str, Any]] | None = None,
    horizon_hours: int = 24,
    osrm_lookup: dict[tuple[str, str], dict[str, Any]] | None = None,
    buyer_committed_kg: dict[str, int] | None = None,
) -> tuple[bool, list[str]]:
    """Independently validate all 25 hard operational, timing, routing, and capacity constraints."""
    errors: list[str] = []
    restricted = set(weather_restricted_hours or [])

    field_map = {f["id"]: f for f in fields}
    res_map = {r["id"]: r for r in resources}
    buyer_map = {b["id"]: b for b in buyers}

    baler_tasks_seq: dict[str, list[tuple[float, float, dict[str, Any]]]] = defaultdict(list)
    truck_trips_seq: dict[str, list[tuple[float, float, dict[str, Any]]]] = defaultdict(list)
    baler_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    truck_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    buyer_total_kg: dict[str, int] = defaultdict(int)
    buyer_hourly_kg: dict[tuple[str, int], int] = defaultdict(int)
    field_task_kg: dict[str, int] = defaultdict(int)

    for kid, committed in (buyer_committed_kg or {}).items():
        buyer_total_kg[kid] += int(committed)

    for lock in locked_reservations or []:
        rid = lock["resource_id"]
        res = res_map.get(rid)
        if not _is_finite_nonneg(lock.get("start_hour")) or not _is_finite_nonneg(lock.get("end_hour")):
            errors.append(f"Locked reservation for resource {rid} has invalid timestamps")
            continue
        ls, le = float(lock["start_hour"]), float(lock["end_hour"])
        if le <= ls + EPS:
            errors.append(f"Locked reservation for resource {rid} has non-positive duration")
            continue
        if res:
            if res["resource_type"] == "baler":
                baler_intervals[rid].append((ls, le, f"locked:{lock['field_id']}"))
            else:
                truck_intervals[rid].append((ls, le, f"locked:{lock['field_id']}"))

    trips_by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    task_ids = {t["id"] for t in tasks}
    for trip in trips:
        if trip.get("task_id") not in task_ids:
            errors.append(f"Orphan trip {trip.get('id')} references unknown task {trip.get('task_id')}")
        trips_by_task[trip["task_id"]].append(trip)

    for task in tasks:
        fid = task.get("field_id")
        bid = task.get("baler_id")
        kid = task.get("buyer_id")
        field = field_map.get(fid)
        baler = res_map.get(bid)
        buyer = buyer_map.get(kid)

        if not field:
            errors.append(f"Task references unknown field {fid}")
            continue
        if not baler or baler["resource_type"] != "baler":
            errors.append(f"Task for {field['name']} references invalid baler {bid}")
            continue
        if baler["status"] != "available":
            errors.append(f"Baler {baler['name']} is {baler['status']} (not available)")
        if not buyer or buyer["status"] != "active":
            errors.append(f"Buyer {kid} is inactive or missing for {field['name']}")
            continue

        crop = field["crop_type"].strip().lower()
        accepted = [c.strip().lower() for c in buyer["accepted_crops"]]
        if crop not in accepted:
            errors.append(
                f"Buyer {buyer['name']} does not accept {crop} from {field['name']}"
            )

        assigned_kg = int(task.get("assigned_kg", 0))
        target_kg = get_remaining_residue_kg(field)
        if target_kg <= 0:
            errors.append(f"Field {field['name']} has zero remaining residue and cannot be scheduled")
        if assigned_kg <= 0 or assigned_kg > target_kg:
            errors.append(
                f"Assigned residue {assigned_kg} kg invalid for {field['name']} (remaining {target_kg} kg)"
            )
        field_task_kg[fid] += assigned_kg

        if not all(
            _is_finite_nonneg(task.get(k))
            for k in ("baling_start_hour", "baling_end_hour", "clearance_hour", "delivery_hour")
        ):
            errors.append(f"Task for {field['name']} contains non-finite or negative timestamps")
            continue

        b_start = float(task["baling_start_hour"])
        b_end = float(task["baling_end_hour"])
        clearance = float(task["clearance_hour"])
        delivery = float(task["delivery_hour"])

        if b_end <= b_start + EPS:
            errors.append(f"Baling duration must be positive for {field['name']}")
        if b_end > float(horizon_hours) + EPS or delivery > float(horizon_hours) + EPS:
            errors.append(
                f"Task for {field['name']} exceeds planning horizon ({horizon_hours}h)"
            )
        if b_start < float(field["ready_hour"]) - EPS:
            errors.append(
                f"Baling on {field['name']} starts at {b_start:.2f}h before ready hour {field['ready_hour']}"
            )
        if b_start < float(baler["available_from_hour"]) - EPS:
            errors.append(f"Baler {baler['name']} starts before availability window")
        if b_end > float(baler["available_until_hour"]) + EPS:
            errors.append(f"Baler {baler['name']} exceeds availability window")
        if clearance > float(field["deadline_hour"]) + EPS:
            errors.append(
                f"Field {field['name']} clearance {clearance:.2f}h exceeds deadline {field['deadline_hour']}h"
            )
        if clearance < b_end - EPS:
            errors.append(
                f"Field {field['name']} clearance timestamp {clearance:.2f}h precedes baling end {b_end:.2f}h"
            )

        min_bale_dur = assigned_kg / float(baler["processing_kg_per_hour"])
        if (b_end - b_start) + EPS < min_bale_dur:
            errors.append(
                f"Baling duration ({b_end - b_start:.2f}h) below required {min_bale_dur:.2f}h for {field['name']}"
            )

        for h in range(int(math.floor(b_start)), int(math.floor(max(b_start, b_end - EPS))) + 1):
            if h in restricted and b_end > h + EPS and b_start < h + 1 - EPS:
                errors.append(
                    f"Baling on {field['name']} overlaps weather-restricted hour {h}"
                )

        baler_intervals[bid].append((b_start, b_end, field["name"]))
        baler_tasks_seq[bid].append((b_start, b_end, field))

        task_trips = sorted(
            trips_by_task.get(task["id"], []),
            key=lambda tr: float(tr.get("pickup_start_hour", 0)),
        )
        if not task_trips:
            errors.append(f"No transportation trips scheduled for {field['name']}")
            continue

        trip_kg_sum = 0
        max_pickup_dep = 0.0
        max_unload_end = 0.0

        for tr in task_trips:
            if tr.get("field_id") != fid:
                errors.append(
                    f"Trip {tr.get('id')} field_id {tr.get('field_id')} mismatches task field_id {fid}"
                )
                continue
            if tr.get("buyer_id") != kid:
                errors.append(
                    f"Trip {tr.get('id')} buyer_id {tr.get('buyer_id')} mismatches task buyer_id {kid}"
                )
                continue

            tid = tr.get("truck_id")
            truck = res_map.get(tid)
            if not truck or truck["resource_type"] != "truck":
                errors.append(f"Invalid truck {tid} in trip for {field['name']}")
                continue
            if truck["status"] != "available":
                errors.append(f"Truck {truck['name']} is {truck['status']} (not available)")

            load_kg = int(tr.get("load_kg", 0))
            if load_kg <= 0 or load_kg > int(truck["load_capacity_kg"]):
                errors.append(
                    f"Trip load {load_kg} kg exceeds {truck['name']} capacity {truck['load_capacity_kg']} kg"
                )
            trip_kg_sum += load_kg

            if not all(
                _is_finite_nonneg(tr.get(k))
                for k in ("pickup_start_hour", "arrival_buyer_hour", "unload_end_hour")
            ):
                errors.append(f"Trip for {field['name']} has non-finite or negative timestamps")
                continue

            p_start = float(tr["pickup_start_hour"])
            arr_h = float(tr["arrival_buyer_hour"])
            u_end = float(tr["unload_end_hour"])

            if arr_h <= p_start + EPS or u_end <= arr_h + EPS:
                errors.append(
                    f"Trip timestamps out of order for {field['name']} (pickup={p_start}, arr={arr_h}, unload={u_end})"
                )
            if u_end > float(horizon_hours) + EPS:
                errors.append(
                    f"Trip unload {u_end:.2f}h exceeds planning horizon ({horizon_hours}h)"
                )

            _, min_fb_h, _ = compute_distance_and_travel_time(
                field["latitude"], field["longitude"],
                buyer["latitude"], buyer["longitude"],
                float(truck["travel_speed_kmph"]),
                osrm_lookup, field["id"], buyer["id"],
            )
            if (arr_h - p_start) + EPS < LOADING_HOURS + min_fb_h:
                errors.append(
                    f"Trip travel+loading duration ({arr_h - p_start:.2f}h) below required "
                    f"{LOADING_HOURS + min_fb_h:.2f}h for {field['name']} -> {buyer['name']}"
                )
            if (u_end - arr_h) + EPS < UNLOADING_HOURS:
                errors.append(
                    f"Trip unloading duration ({u_end - arr_h:.2f}h) below {UNLOADING_HOURS:.2f}h"
                )

            if p_start < float(truck["available_from_hour"]) - EPS:
                errors.append(f"Truck {truck['name']} starts before availability window")
            if u_end > float(truck["available_until_hour"]) + EPS:
                errors.append(f"Truck {truck['name']} exceeds availability window")
            if p_start < b_start - EPS:
                errors.append(f"Pickup starts before baling begins on {field['name']}")
            if arr_h < float(buyer["available_from_hour"]) - EPS or u_end > float(buyer["available_until_hour"]) + EPS:
                errors.append(
                    f"Delivery to {buyer['name']} outside buyer availability window"
                )
            if p_start + LOADING_HOURS > float(field["deadline_hour"]) + EPS:
                errors.append(
                    f"Truck departure for {field['name']} exceeds field deadline {field['deadline_hour']}h"
                )

            # Baling-before-pickup precedence check
            bale_dur = max(EPS, b_end - b_start)
            baled_by_pickup = assigned_kg * min(
                1.0,
                max(0.0, (p_start + LOADING_HOURS - b_start) / bale_dur),
            )
            if trip_kg_sum > baled_by_pickup + 1.0:
                errors.append(
                    f"Trip on {field['name']} picks up {trip_kg_sum} kg when only {baled_by_pickup:.0f} kg baled"
                )

            for h in range(int(math.floor(p_start)), int(math.floor(max(p_start, p_start + LOADING_HOURS - EPS))) + 1):
                if h in restricted and (p_start + LOADING_HOURS) > h + EPS and p_start < h + 1 - EPS:
                    errors.append(
                        f"Pickup on {field['name']} overlaps weather-restricted hour {h}"
                    )

            max_pickup_dep = max(max_pickup_dep, p_start + LOADING_HOURS)
            max_unload_end = max(max_unload_end, u_end)

            truck_intervals[tid].append((p_start, u_end, field["name"]))
            truck_trips_seq[tid].append(
                (
                    p_start,
                    u_end,
                    {
                        "field": field,
                        "buyer": buyer,
                    },
                )
            )
            buyer_total_kg[kid] += load_kg
            buyer_hourly_kg[(kid, int(arr_h))] += load_kg

        if trip_kg_sum != assigned_kg:
            errors.append(
                f"Trip loads ({trip_kg_sum} kg) != assigned task kg ({assigned_kg} kg) for {field['name']}"
            )
        if clearance + EPS < max_pickup_dep:
            errors.append(
                f"Field {field['name']} clearance timestamp {clearance:.2f}h precedes final pickup departure {max_pickup_dep:.2f}h"
            )
        if delivery + EPS < max_unload_end or delivery < b_end - EPS:
            errors.append(
                f"Delivery timestamp {delivery:.2f}h precedes final trip unload {max_unload_end:.2f}h on {field['name']}"
            )

    for fid, total_f_kg in field_task_kg.items():
        target = get_remaining_residue_kg(field_map[fid])
        if total_f_kg > target:
            errors.append(
                f"Total scheduled kg ({total_f_kg}) exceeds residue ({target}) for {field_map[fid]['name']}"
            )

    # Check baler overlap + depot-to-first-field + inter-field repositioning travel
    for bid, seq in baler_tasks_seq.items():
        baler = res_map[bid]
        seq.sort(key=lambda x: x[0])
        first_s, _, first_f = seq[0]
        _, depot_h, _ = compute_distance_and_travel_time(
            baler["latitude"], baler["longitude"],
            first_f["latitude"], first_f["longitude"],
            float(baler["travel_speed_kmph"]),
            osrm_lookup, baler["id"], first_f["id"],
        )
        if first_s + EPS < float(baler["available_from_hour"]) + depot_h:
            errors.append(
                f"Baler {baler['name']} cannot travel from depot to {first_f['name']} before {first_s:.2f}h (needs {depot_h:.2f}h)"
            )
        for i in range(1, len(seq)):
            _, prev_e, prev_f = seq[i - 1]
            cur_s, _, cur_f = seq[i]
            _, rep_h, _ = compute_distance_and_travel_time(
                prev_f["latitude"], prev_f["longitude"],
                cur_f["latitude"], cur_f["longitude"],
                float(baler["travel_speed_kmph"]),
                osrm_lookup, prev_f["id"], cur_f["id"],
            )
            if cur_s + EPS < prev_e + rep_h:
                errors.append(
                    f"Baler {baler['name']} lacks repositioning time between {prev_f['name']} and {cur_f['name']} (needs {rep_h:.2f}h)"
                )

    for bid, intervals in baler_intervals.items():
        intervals.sort(key=lambda x: x[0])
        for i in range(1, len(intervals)):
            prev_s, prev_e, prev_name = intervals[i - 1]
            cur_s, cur_e, cur_name = intervals[i]
            if cur_s < prev_e - EPS:
                errors.append(
                    f"Baler {res_map[bid]['name']} double-booked between {prev_name} [{prev_s:.2f}-{prev_e:.2f}] and {cur_name} [{cur_s:.2f}-{cur_e:.2f}]"
                )

    # Check truck overlap + depot-to-first-field + buyer-to-next-field repositioning travel
    for tid, seq in truck_trips_seq.items():
        truck = res_map[tid]
        seq.sort(key=lambda x: x[0])
        first_s, _, first_meta = seq[0]
        first_f = first_meta["field"]
        _, depot_h, _ = compute_distance_and_travel_time(
            truck["latitude"], truck["longitude"],
            first_f["latitude"], first_f["longitude"],
            float(truck["travel_speed_kmph"]),
            osrm_lookup, truck["id"], first_f["id"],
        )
        if first_s + EPS < float(truck["available_from_hour"]) + depot_h:
            errors.append(
                f"Truck {truck['name']} cannot travel from depot to {first_f['name']} before {first_s:.2f}h (needs {depot_h:.2f}h)"
            )
        for i in range(1, len(seq)):
            _, prev_u_end, prev_meta = seq[i - 1]
            cur_s, _, cur_meta = seq[i]
            prev_buyer = prev_meta["buyer"]
            cur_f = cur_meta["field"]
            _, rep_h, _ = compute_distance_and_travel_time(
                prev_buyer["latitude"], prev_buyer["longitude"],
                cur_f["latitude"], cur_f["longitude"],
                float(truck["travel_speed_kmph"]),
                osrm_lookup, prev_buyer["id"], cur_f["id"],
            )
            if cur_s + EPS < prev_u_end + rep_h:
                errors.append(
                    f"Truck {truck['name']} lacks repositioning time from {prev_buyer['name']} to {cur_f['name']} (needs {rep_h:.2f}h)"
                )

    for tid, intervals in truck_intervals.items():
        intervals.sort(key=lambda x: x[0])
        for i in range(1, len(intervals)):
            prev_s, prev_e, prev_name = intervals[i - 1]
            cur_s, cur_e, cur_name = intervals[i]
            if cur_s < prev_e - EPS:
                errors.append(
                    f"Truck {res_map[tid]['name']} double-booked between {prev_name} [{prev_s:.2f}-{prev_e:.2f}] and {cur_name} [{cur_s:.2f}-{cur_e:.2f}]"
                )

    for kid, total_kg in buyer_total_kg.items():
        if total_kg > int(buyer_map[kid]["demand_kg"]):
            errors.append(
                f"Buyer {buyer_map[kid]['name']} demand exceeded: {total_kg} > {buyer_map[kid]['demand_kg']}"
            )

    for (kid, hour_b), hour_kg in buyer_hourly_kg.items():
        if hour_kg > int(buyer_map[kid]["intake_kg_per_hour"]):
            errors.append(
                f"Buyer {buyer_map[kid]['name']} hourly intake exceeded in hour {hour_b}: {hour_kg} > {buyer_map[kid]['intake_kg_per_hour']}"
            )

    return len(errors) == 0, errors
