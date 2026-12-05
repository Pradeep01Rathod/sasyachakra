# Sasyachakra — Optimization & Automatic Deadline Rescue Methodology

## 1. Time-Indexed MILP Formulation (`app/engine/optimizer.py`)

Sasyachakra uses SciPy's HiGHS Mixed-Integer Linear Programming solver (`scipy.optimize.milp`).

### Decision Variables
- $z_f \in \{0, 1\}$: whether agricultural field $f$ is fully cleared within the planning horizon.
- $w_{f,k} \in \{0, 1\}$: consistent compatible buyer $k$ assigned to field $f$.
- $x_{f,b,s} \in \{0, 1\}$: baler $b$ starts baling field $f$ at discrete time slot $s$ (default slot width $\Delta t = 0.5\text{ h}$).
- $y_{f,u,k,s} \in \{0, 1\}$: truck $u$ initiates a pickup trip from field $f$ to buyer $k$ at slot $s$.
- $q_{f,u,k,s} \ge 0$: residue mass (kg) carried on that trip, linked via $q_{f,u,k,s} \le \text{cap}_u \cdot y_{f,u,k,s}$.

### Hard Constraints Enforced
1. **Field Clearance & Single Buyer Consistency:** $\sum_{b,s} x_{f,b,s} = z_f$, $\sum_k w_{f,k} = z_f$, $y_{f,u,k,s} \le w_{f,k}$, and $\sum_{u,k,s} q_{f,u,k,s} = R_f \cdot z_f$ where $R_f = \text{remaining\_residue\_kg}(f) > 0$.
2. **Baling-Before-Pickup Precedence:** For every field $f$ and slot $t$, cumulative quantity loaded onto trucks up to $t$ cannot exceed the cumulative fraction baled by $t \cdot \Delta t + \text{LOADING\_HOURS}$.
3. **No Machinery or Truck Double-Booking:** At most one active assignment (plus conservative inter-field / buyer-to-field repositioning buffer and locked completed reservations) occupies any resource slot.
4. **Buyer Demand & Hourly Intake Capacity:** Total deliveries to buyer $k$ respect remaining demand, and arrivals within each integer hour $h$ never exceed `intake_kg_per_hour`.
5. **Weather & Deadline Windows:** Ready hours, field deadlines, planning horizon, resource/buyer availability windows, and weather-restricted hours are strictly enforced.

### Documented Objective Hierarchy
1. Maximize priority- and urgency-weighted field clearances ($1{,}000{,}000 \times \text{priority} \times (1 + 1/\text{window})$ per cleared field).
2. Maximize collected residue mass ($100$ per kg).
3. Minimize baler & truck operating costs ($-1$ per ₹) while preferring higher buyer revenue ($+0.25$ per ₹) and, in rescue mode, preserving unaffected assignments ($+500$ baler / $+200$ buyer continuity bonus).

## 2. Independent Schedule Validation (`app/engine/constraints.py`)
Every generated plan (and every activation request) is verified independently in continuous time across 25 checks including finite ordered timestamps, minimum field-to-buyer driving duration, loading/unloading durations, depot-to-first-field travel, inter-field baler travel, buyer-to-next-field truck repositioning, precedence, crop compatibility, buyer hourly intake, weather restrictions, and planning horizon.

## 3. Automatic Deadline Rescue (`app/engine/rescue_engine.py`)
1. Logs the `DisruptionEvent` (`baler_breakdown`, `truck_breakdown`, `resource_maintenance`, `buyer_cancellation`, `buyer_capacity_reduction`, `weather_disruption`, `transport_delay`, `deadline_change`).
2. Preserves **only genuinely recorded progress** (`completed` tasks/trips and recorded `baled_kg` / `loaded_kg` / `delivered_kg`) and locks their reservations.
3. Re-runs the MILP optimizer on remaining uncollected residue with updated resource/buyer/deadline constraints.
4. If operational rescue fails (`infeasible`), marks affected pending tasks as `disrupted`, releases invalidated reservations, and transitions the active plan to `intervention_required` instead of presenting an invalid schedule as active.
5. In simulation mode, computes the exact same MILP rescue outcome without mutating operational stakeholder records or active plans.
