from __future__ import annotations

from typing import Any, Dict, List


def simulate_water_balance(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    params: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Simple daily dry-spell water balance: demand vs municipal supply + tank storage + recharge."""
    wcfg = params["water"]
    pop = int(grid["population_total"])
    households = int(grid["households_total"])
    dry_days = int(wcfg["dry_spell_days"])
    demand_per_day_l = pop * float(wcfg["demand_lpcd"])
    base_supply_per_day_l = demand_per_day_l * float(wcfg["baseline_supply_fraction"])
    recharge_eff = float(wcfg["recharge_capture_efficiency"])

    tank_storage_l = sum(
        float(catalogue_map.get(p["type"], {}).get("capacity_value", 0.0))
        for p in placements
        if p.get("type") == "rainwater_tank"
    )
    recharge_per_day_l = sum(
        float(catalogue_map.get(p["type"], {}).get("capacity_value", 0.0)) * recharge_eff
        for p in placements
        if p.get("type") == "percolation_pit"
    )

    # Simulate day-by-day storage depletion during dry spell
    storage = tank_storage_l
    shortage_days = 0
    total_deficit_l = 0.0
    for _ in range(dry_days):
        avail = base_supply_per_day_l + recharge_per_day_l + storage
        if avail >= demand_per_day_l:
            drawn = max(0.0, demand_per_day_l - (base_supply_per_day_l + recharge_per_day_l))
            storage = max(0.0, storage - drawn)
        else:
            shortage_days += 1
            total_deficit_l += demand_per_day_l - avail
            storage = 0.0

    # Relative reduction against no-intervention baseline
    baseline_shortage_days = int(grid["baseline"]["water_shortage_days"])
    baseline_total_deficit = max(1.0, (demand_per_day_l - base_supply_per_day_l) * dry_days)
    deficit_ratio = min(1.0, total_deficit_l / baseline_total_deficit)
    est_shortage_days = int(round(baseline_shortage_days * deficit_ratio))
    short_hh_pct = min(1.0, deficit_ratio * 0.45)
    households_short = int(round(households * short_hh_pct))

    return {
        "dry_spell_days": dry_days,
        "daily_demand_liters": round(demand_per_day_l, 0),
        "tank_storage_liters": round(tank_storage_l, 0),
        "daily_recharge_liters": round(recharge_per_day_l, 0),
        "raw_shortage_days": shortage_days,
        "water_shortage_days": est_shortage_days,
        "households_short_of_water": households_short,
        "water_conserved_liters": round(tank_storage_l + recharge_per_day_l * dry_days, 0),
    }
