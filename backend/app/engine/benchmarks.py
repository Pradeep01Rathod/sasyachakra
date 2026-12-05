import time
from collections import defaultdict
from typing import Any
from uuid import uuid4

from app.engine.constraints import (
    LOADING_HOURS,
    UNLOADING_HOURS,
    compute_distance_and_travel_time,
    validate_schedule,
)
from app.engine.helpers import get_remaining_residue_kg
from app.engine.optimizer import run_milp_optimization


def _run_greedy_heuristic(
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    strategy: str,
    horizon_hours: int = 24,
) -> dict[str, Any]:
    """Run a fair, constraint-respecting greedy baseline ('nearest_buyer' or 'edf')."""
    t0 = time.perf_counter()
    avail_balers = [
        r for r in resources if r["resource_type"] == "baler" and r["status"] == "available"
    ]
    avail_trucks = [
        r for r in resources if r["resource_type"] == "truck" and r["status"] == "available"
    ]
    active_buyers = [b for b in buyers if b["status"] == "active"]

    baler_state = {
        b["id"]: (float(b["available_from_hour"]), b["latitude"], b["longitude"], b["id"])
        for b in avail_balers
    }
    truck_state = {
        u["id"]: (float(u["available_from_hour"]), u["latitude"], u["longitude"], u["id"])
        for u in avail_trucks
    }
    buyer_rem_demand = {k["id"]: int(k["demand_kg"]) for k in active_buyers}
    buyer_hourly_used: dict[tuple[str, int], int] = defaultdict(int)

    candidate_fields = [
        f
        for f in fields
        if f.get("status") not in ("completed", "cleared")
        and get_remaining_residue_kg(f) > 0
    ]
    if strategy == "edf":
        candidate_fields.sort(
            key=lambda f: (int(f["deadline_hour"]), -get_remaining_residue_kg(f))
        )
    else:
        def min_buyer_dist(f):
            crop = f["crop_type"].strip().lower()
            dists = [
                compute_distance_and_travel_time(
                    f["latitude"], f["longitude"], k["latitude"], k["longitude"], 40.0
                )[0]
                for k in active_buyers
                if crop in [c.strip().lower() for c in k["accepted_crops"]]
            ]
            return min(dists) if dists else 1e9

        candidate_fields.sort(key=min_buyer_dist)

    tasks: list[dict[str, Any]] = []
    trips: list[dict[str, Any]] = []
    unserved_reasons: list[dict[str, Any]] = []

    for f in candidate_fields:
        rem_kg = get_remaining_residue_kg(f)
        crop = f["crop_type"].strip().lower()
        compat_buyers = [
            k
            for k in active_buyers
            if crop in [c.strip().lower() for c in k["accepted_crops"]]
            and buyer_rem_demand[k["id"]] >= rem_kg
        ]
        if not compat_buyers or not avail_balers or not avail_trucks:
            unserved_reasons.append(
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "reason": "No compatible buyer with sufficient demand or no available equipment.",
                }
            )
            continue

        if strategy == "nearest_buyer":
            compat_buyers.sort(
                key=lambda k: compute_distance_and_travel_time(
                    f["latitude"], f["longitude"], k["latitude"], k["longitude"], 40.0
                )[0]
            )
        else:
            compat_buyers.sort(
                key=lambda k: (
                    compute_distance_and_travel_time(
                        f["latitude"], f["longitude"], k["latitude"], k["longitude"], 40.0
                    )[0],
                    -float(k["price_per_kg"]),
                )
            )

        # Pick earliest-finishing feasible baler
        best_baler = None
        best_b_end = float("inf")
        best_b_start = 0.0
        best_b_cost = 0.0
        for b in avail_balers:
            free_h, blat, blon, _ = baler_state[b["id"]]
            _, trav_h, _ = compute_distance_and_travel_time(
                blat, blon, f["latitude"], f["longitude"], float(b["travel_speed_kmph"])
            )
            proc_h = rem_kg / float(b["processing_kg_per_hour"])
            b_start = round(max(free_h + trav_h, float(f["ready_hour"])), 4)
            b_end = round(b_start + proc_h, 4)
            if (
                b_end <= float(b["available_until_hour"])
                and b_end <= float(f["deadline_hour"])
                and b_end <= float(horizon_hours)
            ):
                if b_end < best_b_end:
                    best_b_end = b_end
                    best_b_start = b_start
                    best_baler = b
                    best_b_cost = round((proc_h + trav_h) * float(b["cost_per_hour"]), 2)

        if best_baler is None:
            unserved_reasons.append(
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "reason": "No baler can complete baling before deadline.",
                }
            )
            continue

        # Try compatible buyers in ranked order; split trip loads to respect buyer hourly intake!
        assigned_buyer = None
        final_field_trips: list[dict[str, Any]] = []
        final_truck_state = None
        final_hourly_used = None
        attempt_failures: list[str] = []

        for buyer in compat_buyers:
            remaining_to_haul = rem_kg
            field_trips: list[dict[str, Any]] = []
            temp_truck_state = dict(truck_state)
            temp_hourly_used = dict(buyer_hourly_used)
            bale_dur = max(1e-4, best_b_end - best_b_start)
            cum_hauled = 0
            feasible = True
            trip_num = 1
            intake_cap = int(buyer["intake_kg_per_hour"])

            while remaining_to_haul > 0:
                chosen_u = None
                chosen_vals = None
                best_u_end = float("inf")

                for u in avail_trucks:
                    max_truck_cap = int(u["load_capacity_kg"])
                    # Split load if needed so trip never exceeds buyer's hourly intake capacity
                    free_h, ulat, ulon, _ = temp_truck_state[u["id"]]
                    _, to_f_h, _ = compute_distance_and_travel_time(
                        ulat, ulon, f["latitude"], f["longitude"], float(u["travel_speed_kmph"])
                    )
                    fb_dist, fb_h, fb_src = compute_distance_and_travel_time(
                        f["latitude"],
                        f["longitude"],
                        buyer["latitude"],
                        buyer["longitude"],
                        float(u["travel_speed_kmph"]),
                    )

                    # Find earliest feasible pickup slot respecting baling precedence and buyer hourly intake
                    base_p = max(free_h + to_f_h, best_b_start)
                    for hr_offset in range(0, horizon_hours + 1):
                        cand_load = min(remaining_to_haul, max_truck_cap, intake_cap)
                        req_baled_h = best_b_start + bale_dur * (
                            (cum_hauled + cand_load) / rem_kg
                        )
                        p_start = round(max(base_p, req_baled_h - LOADING_HOURS), 4)
                        if hr_offset > 0:
                            # Jump to next hour boundary at buyer if previous hour was full
                            target_arr_hr = int(p_start + LOADING_HOURS + fb_h) + hr_offset
                            p_start = round(
                                max(p_start, float(target_arr_hr) - LOADING_HOURS - fb_h),
                                4,
                            )

                        arr_h = round(p_start + LOADING_HOURS + fb_h, 4)
                        u_end = round(arr_h + UNLOADING_HOURS, 4)
                        if (
                            p_start + LOADING_HOURS > float(f["deadline_hour"])
                            or u_end > float(buyer["available_until_hour"])
                            or u_end > float(u["available_until_hour"])
                            or u_end > float(horizon_hours)
                        ):
                            break

                        arr_bucket = int(arr_h)
                        rem_hr_intake = intake_cap - temp_hourly_used.get(
                            (buyer["id"], arr_bucket), 0
                        )
                        if rem_hr_intake <= 0:
                            continue

                        actual_load = min(remaining_to_haul, max_truck_cap, rem_hr_intake)
                        # Re-check baling precedence for actual_load
                        req_actual_baled_h = best_b_start + bale_dur * (
                            (cum_hauled + actual_load) / rem_kg
                        )
                        p_start = round(max(p_start, req_actual_baled_h - LOADING_HOURS), 4)
                        arr_h = round(p_start + LOADING_HOURS + fb_h, 4)
                        u_end = round(arr_h + UNLOADING_HOURS, 4)
                        arr_bucket = int(arr_h)
                        if (
                            actual_load > 0
                            and arr_h >= float(buyer["available_from_hour"])
                            and p_start + LOADING_HOURS <= float(f["deadline_hour"])
                            and u_end <= float(buyer["available_until_hour"])
                            and u_end <= float(u["available_until_hour"])
                            and u_end <= float(horizon_hours)
                            and temp_hourly_used.get((buyer["id"], arr_bucket), 0) + actual_load
                            <= intake_cap
                        ):
                            if u_end < best_u_end:
                                best_u_end = u_end
                                chosen_u = u
                                chosen_vals = (
                                    actual_load,
                                    p_start,
                                    arr_h,
                                    u_end,
                                    fb_dist,
                                    fb_src,
                                    to_f_h,
                                    fb_h,
                                )
                            break

                if chosen_u is None or chosen_vals is None:
                    feasible = False
                    break

                load_kg, p_start, arr_h, u_end, fb_dist, fb_src, to_f_h, fb_h = chosen_vals
                t_cost = round(
                    (LOADING_HOURS + fb_h + UNLOADING_HOURS + to_f_h)
                    * float(chosen_u["cost_per_hour"]),
                    2,
                )
                field_trips.append(
                    {
                        "id": str(uuid4()),
                        "field_id": f["id"],
                        "truck_id": chosen_u["id"],
                        "buyer_id": buyer["id"],
                        "trip_number": trip_num,
                        "load_kg": load_kg,
                        "pickup_start_hour": p_start,
                        "arrival_buyer_hour": arr_h,
                        "unload_end_hour": u_end,
                        "distance_km": fb_dist,
                        "distance_source": fb_src,
                        "trip_cost_inr": t_cost,
                        "status": "pending",
                    }
                )
                temp_truck_state[chosen_u["id"]] = (
                    u_end,
                    buyer["latitude"],
                    buyer["longitude"],
                    buyer["id"],
                )
                temp_hourly_used[(buyer["id"], int(arr_h))] = (
                    temp_hourly_used.get((buyer["id"], int(arr_h)), 0) + load_kg
                )
                cum_hauled += load_kg
                remaining_to_haul -= load_kg
                trip_num += 1

            if feasible:
                assigned_buyer = buyer
                final_field_trips = field_trips
                final_truck_state = temp_truck_state
                final_hourly_used = temp_hourly_used
                break
            attempt_failures.append(f"{buyer['name']}: insufficient truck/intake window")

        if assigned_buyer is None:
            unserved_reasons.append(
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "reason": "; ".join(attempt_failures) or "No feasible buyer/truck assignment.",
                }
            )
            continue

        task_id = str(uuid4())
        for tr in final_field_trips:
            tr["task_id"] = task_id
            trips.append(tr)
        truck_state = final_truck_state  # type: ignore[assignment]
        buyer_hourly_used = defaultdict(int, final_hourly_used)  # type: ignore[arg-type]
        buyer_rem_demand[assigned_buyer["id"]] -= rem_kg
        baler_state[best_baler["id"]] = (
            best_b_end,
            f["latitude"],
            f["longitude"],
            f["id"],
        )

        clearance_h = round(
            max(
                best_b_end,
                max(tr["pickup_start_hour"] + LOADING_HOURS for tr in final_field_trips),
            ),
            4,
        )
        delivery_h = round(max(tr["unload_end_hour"] for tr in final_field_trips), 4)
        op_cost = round(best_b_cost + sum(tr["trip_cost_inr"] for tr in final_field_trips), 2)
        rev = round(rem_kg * float(assigned_buyer["price_per_kg"]), 2)
        tasks.append(
            {
                "id": task_id,
                "field_id": f["id"],
                "baler_id": best_baler["id"],
                "buyer_id": assigned_buyer["id"],
                "assigned_kg": rem_kg,
                "baling_start_hour": best_b_start,
                "baling_end_hour": best_b_end,
                "clearance_hour": clearance_h,
                "delivery_hour": delivery_h,
                "deadline_slack_hours": round(float(f["deadline_hour"]) - clearance_h, 4),
                "operating_cost_inr": op_cost,
                "expected_revenue_inr": rev,
            }
        )

    runtime_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    valid, v_errs = validate_schedule(
        fields=fields,
        resources=resources,
        buyers=buyers,
        tasks=tasks,
        trips=trips,
        horizon_hours=horizon_hours,
    )
    return {
        "tasks": tasks,
        "trips": trips,
        "runtime_ms": runtime_ms,
        "validator_passed": valid,
        "validator_errors": v_errs,
        "unserved_reasons": unserved_reasons,
    }


def _summarize_metrics(
    name: str,
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    trips: list[dict[str, Any]],
    runtime_ms: float,
    validator_passed: bool,
) -> dict[str, Any]:
    total_fields = len(fields)
    total_residue = sum(int(f["residue_kg"]) for f in fields)
    cleared_fields = len(tasks)
    collected_kg = sum(int(t["assigned_kg"]) for t in tasks)
    unserved_kg = max(0, total_residue - collected_kg)
    missed_deadlines = total_fields - cleared_fields
    clearance_rate_pct = round((cleared_fields / total_fields) * 100.0, 1) if total_fields else 0.0
    total_distance_km = round(sum(float(tr["distance_km"]) for tr in trips), 2)
    operating_cost_inr = round(sum(float(t["operating_cost_inr"]) for t in tasks), 2)
    farmer_revenue_inr = round(sum(float(t["expected_revenue_inr"]) for t in tasks), 2)

    balers = [r for r in resources if r["resource_type"] == "baler" and r["status"] == "available"]
    total_baler_avail_h = sum(
        float(b["available_until_hour"]) - float(b["available_from_hour"]) for b in balers
    )
    used_baler_h = sum(float(t["baling_end_hour"]) - float(t["baling_start_hour"]) for t in tasks)
    machinery_util_pct = (
        round((used_baler_h / total_baler_avail_h) * 100.0, 1)
        if total_baler_avail_h > 0
        else 0.0
    )

    return {
        "algorithm": name,
        "fully_cleared_fields": cleared_fields,
        "total_fields": total_fields,
        "timely_clearance_rate_pct": clearance_rate_pct,
        "residue_planned_kg": collected_kg,
        "residue_collected_kg": collected_kg,
        "residue_unserved_kg": unserved_kg,
        "missed_or_unserved_fields": missed_deadlines,
        "total_travel_distance_km": total_distance_km,
        "operating_cost_inr": operating_cost_inr,
        "potential_revenue_inr": farmer_revenue_inr,
        "net_economic_value_inr": round(farmer_revenue_inr - operating_cost_inr, 2),
        "machinery_utilization_pct": machinery_util_pct,
        "runtime_ms": runtime_ms,
        "validator_passed": validator_passed,
    }


def run_benchmark_comparison(
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    horizon_hours: int = 24,
) -> dict[str, Any]:
    """Compare Nearest Compatible Buyer, Earliest Deadline First, and Sasyachakra MILP."""
    nearest = _run_greedy_heuristic(
        fields, resources, buyers, strategy="nearest_buyer", horizon_hours=horizon_hours
    )
    edf = _run_greedy_heuristic(
        fields, resources, buyers, strategy="edf", horizon_hours=horizon_hours
    )
    milp_res = run_milp_optimization(
        fields=fields,
        resources=resources,
        buyers=buyers,
        horizon_hours=horizon_hours,
        slot_minutes=30,
        use_osrm=False,
    )

    results = [
        _summarize_metrics(
            "Nearest Compatible Buyer",
            fields,
            resources,
            nearest["tasks"],
            nearest["trips"],
            nearest["runtime_ms"],
            nearest["validator_passed"],
        ),
        _summarize_metrics(
            "Earliest Deadline First",
            fields,
            resources,
            edf["tasks"],
            edf["trips"],
            edf["runtime_ms"],
            edf["validator_passed"],
        ),
        _summarize_metrics(
            "Sasyachakra MILP Optimizer",
            fields,
            resources,
            milp_res["tasks"],
            milp_res["trips"],
            milp_res["runtime_ms"],
            milp_res["validator_passed"],
        ),
    ]

    return {
        "dataset_summary": {
            "total_fields": len(fields),
            "total_residue_kg": sum(int(f["residue_kg"]) for f in fields),
            "available_balers": sum(
                1 for r in resources if r["resource_type"] == "baler" and r["status"] == "available"
            ),
            "available_trucks": sum(
                1 for r in resources if r["resource_type"] == "truck" and r["status"] == "available"
            ),
            "active_buyers": sum(1 for b in buyers if b["status"] == "active"),
        },
        "constraints_note": (
            "All three algorithms enforce identical hard constraints (crop compatibility, "
            "deadlines, baling-before-pickup precedence, truck capacity, load-splitting for "
            "buyer hourly intake, no double-booking, travel/repositioning, and horizon) "
            "verified by the independent validator."
        ),
        "comparisons": results,
    }
