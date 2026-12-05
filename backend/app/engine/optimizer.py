import math
import time
from collections import defaultdict
from typing import Any
from uuid import uuid4

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from app.engine.constraints import (
    LOADING_HOURS,
    UNLOADING_HOURS,
    compute_distance_and_travel_time,
    validate_schedule,
)
from app.engine.helpers import get_remaining_residue_kg
from app.services.routing_service import compute_route_matrix


def _ceil_slots(hours: float, dt: float) -> int:
    if hours <= 0:
        return 0
    return int(math.ceil((hours - 1e-9) / dt))


def _is_weather_blocked(
    start_slot: int,
    dur_slots: int,
    dt: float,
    restricted_hours: set[int],
) -> bool:
    if not restricted_hours:
        return False
    for s in range(start_slot, start_slot + max(1, dur_slots)):
        h = int(s * dt)
        if h in restricted_hours:
            return True
    return False


def _diagnose_field_infeasibility(
    field: dict[str, Any],
    balers: list[dict[str, Any]],
    trucks: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    horizon_hours: int,
    weather_restricted_hours: set[int],
) -> list[str]:
    reasons: list[str] = []
    crop = field["crop_type"].strip().lower()
    rem_kg = get_remaining_residue_kg(field)

    compat_buyers = [
        b
        for b in buyers
        if b["status"] == "active"
        and crop in [c.strip().lower() for c in b["accepted_crops"]]
    ]
    if not compat_buyers:
        reasons.append(f"No active biomass buyer accepts crop type '{crop}'.")

    avail_balers = [b for b in balers if b["status"] == "available"]
    if not avail_balers:
        reasons.append("No balers are currently available.")

    avail_trucks = [t for t in trucks if t["status"] == "available"]
    if not avail_trucks:
        reasons.append("No trucks are currently available.")

    if compat_buyers and avail_balers and avail_trucks:
        fastest_baler = max(avail_balers, key=lambda b: b["processing_kg_per_hour"])
        min_bale_h = rem_kg / float(fastest_baler["processing_kg_per_hour"])
        window_h = min(float(field["deadline_hour"]), float(horizon_hours)) - float(
            field["ready_hour"]
        )
        if min_bale_h + LOADING_HOURS > window_h:
            reasons.append(
                f"Required baling time ({min_bale_h:.2f}h) exceeds available window "
                f"({window_h:.2f}h before deadline hour {field['deadline_hour']})."
            )
        else:
            total_compat_demand = sum(int(b["demand_kg"]) for b in compat_buyers)
            if total_compat_demand < rem_kg:
                reasons.append(
                    f"Compatible buyer demand ({total_compat_demand} kg) is less than field residue ({rem_kg} kg)."
                )
            elif weather_restricted_hours and all(
                h in weather_restricted_hours
                for h in range(int(field["ready_hour"]), int(field["deadline_hour"]))
            ):
                reasons.append(
                    "All hours before the field deadline are blocked by weather restrictions."
                )
            else:
                reasons.append(
                    "Insufficient shared machinery, truck capacity, or buyer intake slots before the deadline."
                )

    return reasons


def run_milp_optimization(
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    horizon_hours: int = 24,
    slot_minutes: int = 30,
    weather_restricted_hours: list[int] | None = None,
    use_osrm: bool = False,
    locked_reservations: list[dict[str, Any]] | None = None,
    previous_assignments: dict[str, dict[str, Any]] | None = None,
    buyer_committed_kg: dict[str, int] | None = None,
    mode: str = "initial",
) -> dict[str, Any]:
    """Solve the deadline-aware crop residue scheduling problem using SciPy MILP."""
    t_start = time.perf_counter()
    dt = slot_minutes / 60.0
    num_slots = int(math.ceil(horizon_hours / dt))
    restricted_set = set(weather_restricted_hours or [])

    active_fields = [
        f
        for f in fields
        if f.get("status") not in ("completed", "cleared")
        and get_remaining_residue_kg(f) > 0
    ]
    balers = [r for r in resources if r["resource_type"] == "baler"]
    trucks = [r for r in resources if r["resource_type"] == "truck"]
    avail_balers = [b for b in balers if b["status"] == "available"]
    avail_trucks = [t for t in trucks if t["status"] == "available"]
    active_buyers = [k for k in buyers if k["status"] == "active"]

    osrm_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    if use_osrm and active_fields and (avail_balers or avail_trucks) and active_buyers:
        try:
            nodes = (
                [{"id": f["id"], "latitude": f["latitude"], "longitude": f["longitude"]} for f in active_fields]
                + [{"id": r["id"], "latitude": r["latitude"], "longitude": r["longitude"]} for r in avail_balers + avail_trucks]
                + [{"id": k["id"], "latitude": k["latitude"], "longitude": k["longitude"]} for k in active_buyers]
            )
            rm = compute_route_matrix(nodes, nodes, speed_kmph=35.0, use_osrm=True)
            for row in rm["matrix"]:
                for cell in row:
                    osrm_lookup[(cell["origin_id"], cell["destination_id"])] = cell
        except Exception:
            osrm_lookup = {}

    locked_slots: dict[str, set[int]] = defaultdict(set)
    for lock in locked_reservations or []:
        s_idx = max(0, int(math.floor(float(lock["start_hour"]) / dt)))
        e_idx = min(num_slots, int(math.ceil(float(lock["end_hour"]) / dt)))
        for sl in range(s_idx, e_idx):
            locked_slots[lock["resource_id"]].add(sl)

    baler_reposition_slots: dict[str, int] = {}
    for b in avail_balers:
        max_dist = 0.0
        for f1 in active_fields:
            for f2 in active_fields:
                if f1["id"] != f2["id"]:
                    d, _, _ = compute_distance_and_travel_time(
                        f1["latitude"], f1["longitude"],
                        f2["latitude"], f2["longitude"],
                        float(b["travel_speed_kmph"]),
                        osrm_lookup, f1["id"], f2["id"],
                    )
                    max_dist = max(max_dist, d)
        baler_reposition_slots[b["id"]] = (
            _ceil_slots(max_dist / float(b["travel_speed_kmph"]), dt)
            if len(active_fields) > 1
            else 0
        )

    truck_reposition_slots: dict[str, int] = {}
    for u in avail_trucks:
        max_dist = 0.0
        for k in active_buyers:
            for f in active_fields:
                d, _, _ = compute_distance_and_travel_time(
                    k["latitude"], k["longitude"],
                    f["latitude"], f["longitude"],
                    float(u["travel_speed_kmph"]),
                    osrm_lookup, k["id"], f["id"],
                )
                max_dist = max(max_dist, d)
        truck_reposition_slots[u["id"]] = _ceil_slots(
            max_dist / float(u["travel_speed_kmph"]), dt
        )

    candidate_fields: list[dict[str, Any]] = []
    pre_infeasible: list[dict[str, Any]] = []

    for f in active_fields:
        crop = f["crop_type"].strip().lower()
        compat_buyers = [
            k
            for k in active_buyers
            if crop in [c.strip().lower() for c in k["accepted_crops"]]
        ]
        if not compat_buyers or not avail_balers or not avail_trucks:
            pre_infeasible.append(
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "crop_type": f["crop_type"],
                    "residue_kg": get_remaining_residue_kg(f),
                    "deadline_hour": int(f["deadline_hour"]),
                    "reasons": _diagnose_field_infeasibility(
                        f, balers, trucks, buyers, horizon_hours, restricted_set
                    ),
                }
            )
        else:
            candidate_fields.append(f)

    if not candidate_fields:
        runtime_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        return {
            "solver_status": "infeasible" if active_fields else "optimal",
            "runtime_ms": runtime_ms,
            "tasks": [],
            "trips": [],
            "unserved_fields": pre_infeasible,
            "objective_summary": {
                "cleared_fields": 0,
                "scheduled_kg": 0,
                "total_cost_inr": 0.0,
                "expected_revenue_inr": 0.0,
            },
            "validator_passed": True,
            "validator_errors": [],
        }

    var_names: list[str] = []
    integrality: list[int] = []
    lb: list[float] = []
    ub: list[float] = []
    c_obj: list[float] = []

    z_idx: dict[int, int] = {}
    w_idx: dict[tuple[int, int], int] = {}
    x_vars: dict[tuple[int, int, int], dict[str, Any]] = {}
    y_vars: dict[tuple[int, int, int, int], dict[str, Any]] = {}
    q_vars: dict[tuple[int, int, int, int], int] = {}

    for fi, f in enumerate(candidate_fields):
        rem_kg = get_remaining_residue_kg(f)
        priority = int(f.get("priority") or 1)
        window_span = max(1, int(f["deadline_hour"]) - int(f["ready_hour"]))
        urgency = 1.0 + (1.0 / window_span)
        clearance_reward = 1_000_000.0 * priority * urgency + 100.0 * rem_kg

        idx = len(var_names)
        var_names.append(f"z_{f['id']}")
        integrality.append(1)
        lb.append(0.0)
        ub.append(1.0)
        c_obj.append(-clearance_reward)
        z_idx[fi] = idx

        crop = f["crop_type"].strip().lower()
        for ki, k in enumerate(active_buyers):
            if crop not in [c.strip().lower() for c in k["accepted_crops"]]:
                continue
            wk = len(var_names)
            var_names.append(f"w_{fi}_{ki}")
            integrality.append(1)
            lb.append(0.0)
            ub.append(1.0)
            prev_buyer = (previous_assignments or {}).get(f["id"], {}).get("buyer_id")
            buyer_bonus = 200.0 if (mode == "rescue" and prev_buyer == k["id"]) else 0.0
            c_obj.append(-buyer_bonus)
            w_idx[(fi, ki)] = wk

    for fi, f in enumerate(candidate_fields):
        rem_kg = get_remaining_residue_kg(f)
        deadline_slot = min(num_slots, int(math.floor(float(f["deadline_hour"]) / dt)))
        ready_slot = max(0, int(math.ceil(float(f["ready_hour"]) / dt)))

        for bi, b in enumerate(avail_balers):
            proc_hours = rem_kg / float(b["processing_kg_per_hour"])
            proc_slots = _ceil_slots(proc_hours, dt)
            depot_dist, depot_h, _ = compute_distance_and_travel_time(
                b["latitude"], b["longitude"],
                f["latitude"], f["longitude"],
                float(b["travel_speed_kmph"]),
                osrm_lookup, b["id"], f["id"],
            )
            depot_slots = _ceil_slots(depot_h, dt)
            rep_slots = baler_reposition_slots[b["id"]]
            b_from_slot = int(math.ceil((float(b["available_from_hour"]) + depot_h) / dt))
            b_until_slot = min(num_slots, int(math.floor(float(b["available_until_hour"]) / dt)))

            earliest_s = max(ready_slot, b_from_slot)
            latest_s = min(deadline_slot, b_until_slot) - proc_slots
            if latest_s < earliest_s:
                continue

            cost_val = (proc_hours + depot_h) * float(b["cost_per_hour"])
            prev_baler = (previous_assignments or {}).get(f["id"], {}).get("baler_id")
            continuity_bonus = 500.0 if (mode == "rescue" and prev_baler == b["id"]) else 0.0

            for s in range(earliest_s, latest_s + 1):
                if _is_weather_blocked(s, proc_slots, dt, restricted_set):
                    continue
                busy_end = min(num_slots, s + proc_slots + rep_slots)
                if any(sl in locked_slots[b["id"]] for sl in range(s, busy_end)):
                    continue

                v_idx = len(var_names)
                var_names.append(f"x_{fi}_{bi}_{s}")
                integrality.append(1)
                lb.append(0.0)
                ub.append(1.0)
                c_obj.append(cost_val - continuity_bonus + 0.01 * s)
                x_vars[(fi, bi, s)] = {
                    "idx": v_idx,
                    "fi": fi,
                    "bi": bi,
                    "s": s,
                    "proc_slots": proc_slots,
                    "busy_end": busy_end,
                    "proc_hours": proc_hours,
                    "depot_dist": depot_dist,
                    "depot_h": depot_h,
                    "cost": cost_val,
                }

    for fi, f in enumerate(candidate_fields):
        rem_kg = get_remaining_residue_kg(f)
        crop = f["crop_type"].strip().lower()
        deadline_slot = min(num_slots, int(math.floor(float(f["deadline_hour"]) / dt)))
        ready_slot = max(0, int(math.ceil(float(f["ready_hour"]) / dt)))

        for ki, k in enumerate(active_buyers):
            if crop not in [c.strip().lower() for c in k["accepted_crops"]]:
                continue
            k_from_h = float(k["available_from_hour"])
            k_until_h = float(k["available_until_hour"])

            for ui, u in enumerate(avail_trucks):
                u_until_slot = min(num_slots, int(math.floor(float(u["available_until_hour"]) / dt)))
                _, depot_h, _ = compute_distance_and_travel_time(
                    u["latitude"], u["longitude"],
                    f["latitude"], f["longitude"],
                    float(u["travel_speed_kmph"]),
                    osrm_lookup, u["id"], f["id"],
                )
                u_from_slot = int(math.ceil((float(u["available_from_hour"]) + depot_h) / dt))
                fb_dist, fb_h, fb_src = compute_distance_and_travel_time(
                    f["latitude"], f["longitude"],
                    k["latitude"], k["longitude"],
                    float(u["travel_speed_kmph"]),
                    osrm_lookup, f["id"], k["id"],
                )

                trip_active_h = LOADING_HOURS + fb_h + UNLOADING_HOURS
                trip_active_slots = max(1, _ceil_slots(trip_active_h, dt))
                rep_slots = truck_reposition_slots[u["id"]]
                load_slots = max(1, _ceil_slots(LOADING_HOURS, dt))

                earliest_s = max(ready_slot, u_from_slot)
                latest_s = min(
                    deadline_slot - load_slots,
                    u_until_slot - trip_active_slots,
                )
                if latest_s < earliest_s:
                    continue

                trip_cost = (trip_active_h + depot_h * 0.5) * float(u["cost_per_hour"])

                for s in range(earliest_s, latest_s + 1):
                    if _is_weather_blocked(s, load_slots, dt, restricted_set):
                        continue
                    pickup_h = s * dt
                    arrival_h = pickup_h + LOADING_HOURS + fb_h
                    unload_end_h = arrival_h + UNLOADING_HOURS
                    if (
                        arrival_h < k_from_h - 1e-9
                        or unload_end_h > k_until_h + 1e-9
                        or unload_end_h > float(horizon_hours) + 1e-9
                        or unload_end_h > float(u["available_until_hour"]) + 1e-9
                    ):
                        continue
                    busy_end = min(num_slots, s + trip_active_slots + rep_slots)
                    if any(sl in locked_slots[u["id"]] for sl in range(s, busy_end)):
                        continue

                    y_idx = len(var_names)
                    var_names.append(f"y_{fi}_{ui}_{ki}_{s}")
                    integrality.append(1)
                    lb.append(0.0)
                    ub.append(1.0)
                    c_obj.append(trip_cost + 0.005 * s)

                    q_idx = len(var_names)
                    var_names.append(f"q_{fi}_{ui}_{ki}_{s}")
                    integrality.append(0)
                    lb.append(0.0)
                    ub.append(float(min(int(u["load_capacity_kg"]), rem_kg)))
                    c_obj.append(-0.25 * float(k["price_per_kg"]))

                    y_vars[(fi, ui, ki, s)] = {
                        "idx": y_idx,
                        "q_idx": q_idx,
                        "fi": fi,
                        "ui": ui,
                        "ki": ki,
                        "s": s,
                        "busy_end": busy_end,
                        "fb_dist": fb_dist,
                        "fb_h": fb_h,
                        "fb_src": fb_src,
                        "arrival_h": arrival_h,
                        "unload_end_h": unload_end_h,
                        "trip_cost": trip_cost,
                        "cap": float(min(int(u["load_capacity_kg"]), rem_kg)),
                    }
                    q_vars[(fi, ui, ki, s)] = q_idx

    num_vars = len(var_names)
    rows: list[list[float]] = []
    lb_c: list[float] = []
    ub_c: list[float] = []

    def add_constraint(coeffs: dict[int, float], low: float, high: float):
        if not coeffs:
            return
        row = [0.0] * num_vars
        for col, val in coeffs.items():
            row[col] += val
        rows.append(row)
        lb_c.append(low)
        ub_c.append(high)

    # C1: Each cleared field gets 1 baler start
    for fi in range(len(candidate_fields)):
        coeffs = {z_idx[fi]: -1.0}
        for key, meta in x_vars.items():
            if key[0] == fi:
                coeffs[meta["idx"]] = 1.0
        add_constraint(coeffs, 0.0, 0.0)

    # C1b: Each cleared field selects exactly 1 consistent buyer: sum_k w[f,k] - z[f] == 0
    for fi in range(len(candidate_fields)):
        coeffs = {z_idx[fi]: -1.0}
        for (f_k, k_k), col in w_idx.items():
            if f_k == fi:
                coeffs[col] = 1.0
        add_constraint(coeffs, 0.0, 0.0)

    # Link trips to selected buyer w[f,k]
    for (fi, ui, ki, s), y_meta in y_vars.items():
        add_constraint({y_meta["idx"]: 1.0, w_idx[(fi, ki)]: -1.0}, -np.inf, 0.0)

    # C2: Exact delivered residue
    for fi, f in enumerate(candidate_fields):
        rem_kg = float(get_remaining_residue_kg(f))
        coeffs = {z_idx[fi]: -rem_kg}
        for key, q_col in q_vars.items():
            if key[0] == fi:
                coeffs[q_col] = 1.0
        add_constraint(coeffs, 0.0, 0.0)

    # C3: q <= cap * y
    for _, y_meta in y_vars.items():
        add_constraint({y_meta["q_idx"]: 1.0, y_meta["idx"]: -y_meta["cap"]}, -np.inf, 0.0)

    # C4: Baling-before-pickup precedence matching continuous (p_start + LOADING_HOURS)
    for fi, f in enumerate(candidate_fields):
        rem_kg = float(get_remaining_residue_kg(f))
        f_x = [m for k_x, m in x_vars.items() if k_x[0] == fi]
        f_y = [m for k_y, m in y_vars.items() if k_y[0] == fi]
        if not f_x or not f_y:
            continue
        for t in range(num_slots):
            coeffs = {m["q_idx"]: 1.0 for m in f_y if m["s"] <= t}
            if not coeffs:
                continue
            for m in f_x:
                s_b = m["s"]
                if t >= s_b:
                    frac = min(
                        1.0,
                        max(0.0, (t * dt + LOADING_HOURS - s_b * dt) / max(1e-4, m["proc_hours"])),
                    )
                    coeffs[m["idx"]] = -rem_kg * frac
            add_constraint(coeffs, -np.inf, 0.0)

    # C5: No baler double booking
    for bi in range(len(avail_balers)):
        b_x = [m for k_x, m in x_vars.items() if k_x[1] == bi]
        for t in range(num_slots):
            coeffs = {m["idx"]: 1.0 for m in b_x if m["s"] <= t < m["busy_end"]}
            if len(coeffs) > 1:
                add_constraint(coeffs, 0.0, 1.0)

    # C6: No truck double booking
    for ui in range(len(avail_trucks)):
        u_y = [m for k_y, m in y_vars.items() if k_y[1] == ui]
        for t in range(num_slots):
            coeffs = {m["idx"]: 1.0 for m in u_y if m["s"] <= t < m["busy_end"]}
            if len(coeffs) > 1:
                add_constraint(coeffs, 0.0, 1.0)

    # C7: Buyer demand & hourly intake
    for ki, k in enumerate(active_buyers):
        committed = int((buyer_committed_kg or {}).get(k["id"], 0))
        rem_demand = max(0, int(k["demand_kg"]) - committed)
        k_y = [m for k_y, m in y_vars.items() if k_y[2] == ki]
        if not k_y:
            continue
        add_constraint({m["q_idx"]: 1.0 for m in k_y}, 0.0, float(rem_demand))
        intake_hr = float(k["intake_kg_per_hour"])
        for hr in range(horizon_hours):
            hr_coeffs = {m["q_idx"]: 1.0 for m in k_y if int(m["arrival_h"]) == hr}
            if hr_coeffs:
                add_constraint(hr_coeffs, 0.0, intake_hr)

    A_mat = np.array(rows, dtype=float) if rows else np.zeros((1, num_vars), dtype=float)
    lb_arr = np.array(lb_c, dtype=float) if rows else np.array([-np.inf])
    ub_arr = np.array(ub_c, dtype=float) if rows else np.array([np.inf])

    res = milp(
        c=np.array(c_obj, dtype=float),
        integrality=np.array(integrality, dtype=int),
        bounds=Bounds(np.array(lb, dtype=float), np.array(ub, dtype=float)),
        constraints=LinearConstraint(A_mat, lb_arr, ub_arr),
        options={"time_limit": 12.0, "mip_rel_gap": 0.01},
    )

    runtime_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    if res.x is None:
        status_str = "timeout" if res.status == 1 else ("infeasible" if res.status == 2 else "failed")
        return {
            "solver_status": status_str,
            "runtime_ms": runtime_ms,
            "tasks": [],
            "trips": [],
            "unserved_fields": pre_infeasible
            + [
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "crop_type": f["crop_type"],
                    "residue_kg": get_remaining_residue_kg(f),
                    "deadline_hour": int(f["deadline_hour"]),
                    "reasons": _diagnose_field_infeasibility(
                        f, balers, trucks, buyers, horizon_hours, restricted_set
                    ),
                }
                for f in candidate_fields
            ],
            "objective_summary": {
                "cleared_fields": 0,
                "scheduled_kg": 0,
                "total_cost_inr": 0.0,
                "expected_revenue_inr": 0.0,
                "solver_message": res.message,
            },
            "validator_passed": False if active_fields else True,
            "validator_errors": [res.message] if active_fields else [],
        }

    sol = res.x
    cleared_indices = [
        fi for fi in range(len(candidate_fields)) if sol[z_idx[fi]] > 0.5
    ]

    baler_tasks_raw: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for (fi, bi, s), meta in x_vars.items():
        if fi in cleared_indices and sol[meta["idx"]] > 0.5:
            baler_tasks_raw[bi].append(meta)

    baler_exact: dict[int, dict[str, Any]] = {}
    for bi, b_list in baler_tasks_raw.items():
        b = avail_balers[bi]
        b_list.sort(key=lambda m: m["s"])
        cur_lat, cur_lon, cur_id = b["latitude"], b["longitude"], b["id"]
        free_h = float(b["available_from_hour"])
        for m in b_list:
            f = candidate_fields[m["fi"]]
            dist_km, travel_h, _ = compute_distance_and_travel_time(
                cur_lat, cur_lon,
                f["latitude"], f["longitude"],
                float(b["travel_speed_kmph"]),
                osrm_lookup, cur_id, f["id"],
            )
            b_start = round(max(m["s"] * dt, free_h + travel_h, float(f["ready_hour"])), 4)
            b_end = round(b_start + m["proc_hours"], 4)
            baler_exact[m["fi"]] = {
                "baler": b,
                "baling_start_hour": b_start,
                "baling_end_hour": b_end,
                "baler_cost": round((m["proc_hours"] + travel_h) * float(b["cost_per_hour"]), 2),
                "travel_km": dist_km,
            }
            free_h = b_end
            cur_lat, cur_lon, cur_id = f["latitude"], f["longitude"], f["id"]

    truck_trips_raw: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for (fi, ui, ki, s), meta in y_vars.items():
        if fi in cleared_indices and sol[meta["idx"]] > 0.5:
            q_val = int(round(sol[meta["q_idx"]]))
            if q_val > 0:
                meta_copy = dict(meta)
                meta_copy["load_kg"] = q_val
                truck_trips_raw[ui].append(meta_copy)

    trips_by_field: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for u_list in truck_trips_raw.values():
        for m in u_list:
            trips_by_field[m["fi"]].append(m)

    for fi, f_trips in trips_by_field.items():
        target = get_remaining_residue_kg(candidate_fields[fi])
        diff = target - sum(t["load_kg"] for t in f_trips)
        if diff != 0 and f_trips:
            f_trips[-1]["load_kg"] = max(1, f_trips[-1]["load_kg"] + diff)

    exact_trips_by_field: dict[int, list[dict[str, Any]]] = defaultdict(list)
    all_selected_trips = []
    for u_list in truck_trips_raw.values():
        all_selected_trips.extend(u_list)
    all_selected_trips.sort(key=lambda m: (m["s"], m["fi"], m["ui"]))

    truck_state: dict[int, tuple[float, float, float, str]] = {
        ui: (
            float(avail_trucks[ui]["available_from_hour"]),
            avail_trucks[ui]["latitude"],
            avail_trucks[ui]["longitude"],
            avail_trucks[ui]["id"],
        )
        for ui in range(len(avail_trucks))
    }
    field_cum_loaded: dict[int, int] = defaultdict(int)

    for m in all_selected_trips:
        fi = m["fi"]
        ui = m["ui"]
        ki = m["ki"]
        f = candidate_fields[fi]
        u = avail_trucks[ui]
        k = active_buyers[ki]
        b_info = baler_exact.get(fi)
        if b_info is None:
            continue

        free_h, cur_lat, cur_lon, cur_id = truck_state[ui]
        _, to_field_h, _ = compute_distance_and_travel_time(
            cur_lat, cur_lon,
            f["latitude"], f["longitude"],
            float(u["travel_speed_kmph"]),
            osrm_lookup, cur_id, f["id"],
        )

        rem_kg = max(1, get_remaining_residue_kg(f))
        field_cum_loaded[fi] += m["load_kg"]
        b_start = b_info["baling_start_hour"]
        b_end = b_info["baling_end_hour"]
        bale_dur = max(1e-4, b_end - b_start)
        earliest_baled_h = b_start + bale_dur * min(1.0, field_cum_loaded[fi] / rem_kg)

        p_start = round(
            max(
                m["s"] * dt,
                free_h + to_field_h,
                b_start,
                earliest_baled_h - LOADING_HOURS,
                float(k["available_from_hour"]) - LOADING_HOURS - m["fb_h"],
            ),
            4,
        )
        arr_h = round(p_start + LOADING_HOURS + m["fb_h"], 4)
        u_end = round(arr_h + UNLOADING_HOURS, 4)
        trip_cost = round(
            (LOADING_HOURS + m["fb_h"] + UNLOADING_HOURS + to_field_h)
            * float(u["cost_per_hour"]),
            2,
        )
        exact_trips_by_field[fi].append(
            {
                "id": str(uuid4()),
                "field_id": f["id"],
                "truck_id": u["id"],
                "truck_name": u["name"],
                "buyer_id": k["id"],
                "buyer_name": k["name"],
                "buyer_price": float(k["price_per_kg"]),
                "load_kg": m["load_kg"],
                "pickup_start_hour": p_start,
                "arrival_buyer_hour": arr_h,
                "unload_end_hour": u_end,
                "distance_km": m["fb_dist"],
                "distance_source": m["fb_src"],
                "trip_cost_inr": trip_cost,
                "status": "pending",
            }
        )
        truck_state[ui] = (u_end, k["latitude"], k["longitude"], k["id"])

    tasks_out: list[dict[str, Any]] = []
    trips_out: list[dict[str, Any]] = []
    unserved_out: list[dict[str, Any]] = list(pre_infeasible)

    total_cost = 0.0
    total_revenue = 0.0
    total_scheduled_kg = 0

    for fi, f in enumerate(candidate_fields):
        rem_kg = get_remaining_residue_kg(f)
        if fi not in cleared_indices or fi not in baler_exact or not exact_trips_by_field.get(fi):
            unserved_out.append(
                {
                    "field_id": f["id"],
                    "field_name": f["name"],
                    "crop_type": f["crop_type"],
                    "residue_kg": rem_kg,
                    "deadline_hour": int(f["deadline_hour"]),
                    "reasons": _diagnose_field_infeasibility(
                        f, balers, trucks, buyers, horizon_hours, restricted_set
                    ),
                }
            )
            continue

        b_info = baler_exact[fi]
        f_trips = sorted(exact_trips_by_field[fi], key=lambda tr: tr["pickup_start_hour"])
        task_id = str(uuid4())
        for idx_t, tr in enumerate(f_trips, start=1):
            tr["task_id"] = task_id
            tr["trip_number"] = idx_t
            trips_out.append(tr)

        clearance_h = round(
            max(b_info["baling_end_hour"], max(tr["pickup_start_hour"] + LOADING_HOURS for tr in f_trips)),
            4,
        )
        delivery_h = round(max(tr["unload_end_hour"] for tr in f_trips), 4)
        slack_h = round(float(f["deadline_hour"]) - clearance_h, 4)

        primary_buyer_id = f_trips[0]["buyer_id"]
        primary_buyer_name = f_trips[0]["buyer_name"]
        trip_cost_sum = sum(tr["trip_cost_inr"] for tr in f_trips)
        op_cost = round(b_info["baler_cost"] + trip_cost_sum, 2)
        revenue = round(sum(tr["load_kg"] * tr["buyer_price"] for tr in f_trips), 2)

        total_cost += op_cost
        total_revenue += revenue
        total_scheduled_kg += rem_kg

        tasks_out.append(
            {
                "id": task_id,
                "field_id": f["id"],
                "field_name": f["name"],
                "crop_type": f["crop_type"],
                "baler_id": b_info["baler"]["id"],
                "baler_name": b_info["baler"]["name"],
                "buyer_id": primary_buyer_id,
                "buyer_name": primary_buyer_name,
                "assigned_kg": rem_kg,
                "baling_start_hour": b_info["baling_start_hour"],
                "baling_end_hour": b_info["baling_end_hour"],
                "clearance_hour": clearance_h,
                "delivery_hour": delivery_h,
                "deadline_slack_hours": slack_h,
                "operating_cost_inr": op_cost,
                "expected_revenue_inr": revenue,
                "status": "pending",
                "completed_kg": 0,
                "notes": (
                    f"{len(f_trips)} truck trip(s) planned; cleared {slack_h:.2f}h before deadline"
                ),
            }
        )

    valid, v_errors = validate_schedule(
        fields=fields,
        resources=resources,
        buyers=buyers,
        tasks=tasks_out,
        trips=trips_out,
        weather_restricted_hours=weather_restricted_hours,
        locked_reservations=locked_reservations,
        horizon_hours=horizon_hours,
        osrm_lookup=osrm_lookup,
        buyer_committed_kg=buyer_committed_kg,
    )

    if not valid:
        solver_status = "validation_failed"
    elif not tasks_out:
        solver_status = "timeout" if res.status == 1 else "infeasible"
    elif res.status == 0:
        solver_status = "optimal"
    else:
        solver_status = "feasible"

    return {
        "solver_status": solver_status,
        "runtime_ms": runtime_ms,
        "tasks": tasks_out,
        "trips": trips_out,
        "unserved_fields": unserved_out,
        "objective_summary": {
            "cleared_fields": len(tasks_out),
            "unserved_fields": len(unserved_out),
            "scheduled_kg": total_scheduled_kg,
            "total_cost_inr": round(total_cost, 2),
            "expected_revenue_inr": round(total_revenue, 2),
            "net_value_inr": round(total_revenue - total_cost, 2),
            "solver_status_code": int(res.status),
        },
        "validator_passed": valid,
        "validator_errors": v_errors,
    }
