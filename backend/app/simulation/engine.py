from __future__ import annotations

import copy
import hashlib
import json
from collections import OrderedDict
from threading import Lock
from typing import Any, Dict, List

from backend.app.gis.coverage import compute_spatial_coverage
from backend.app.simulation.flood import simulate_flood
from backend.app.simulation.water import simulate_water_balance


# Thread-safe bounded LRU cache keyed by plan + parameters + rainfall hash
_MAX_CACHE_ENTRIES = 512
_SIM_CACHE: OrderedDict[str, Dict[str, Any]] = OrderedDict()
_CACHE_LOCK = Lock()


def clear_simulation_cache() -> None:
    with _CACHE_LOCK:
        _SIM_CACHE.clear()


def _plan_hash(
    ward_id: str,
    placements: List[Dict[str, Any]],
    event: str,
    rainfall_mm_hr: float,
    params: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
) -> str:
    canonical = json.dumps(
        {
            "ward_id": ward_id,
            "event": event,
            "rainfall_mm_hr": round(rainfall_mm_hr, 4),
            "placements": sorted(
                [(p["type"], int(p["x"]), int(p["y"])) for p in placements]
            ),
            "params_sig": {
                "flood": params.get("flood", {}),
                "water": params.get("water", {}),
            },
            "cat_sig": {
                k: {
                    "cap": v.get("capacity_value"),
                    "rad": v.get("effect_radius_m"),
                }
                for k, v in sorted(catalogue_map.items())
            },
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def simulate_plan(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    params: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
    event: str = "design_storm",
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Run unified deterministic community simulation and return SimResult with before/after indicators."""
    rainfall = float(grid["design_rainfall_mm_hr"])
    if event == "extreme_storm":
        rainfall *= 1.25
    elif event == "mild_rain":
        rainfall *= 0.65

    key = _plan_hash(grid["ward_id"], placements, event, rainfall, params, catalogue_map)
    if use_cache:
        with _CACHE_LOCK:
            cached = _SIM_CACHE.get(key)
            if cached is not None:
                _SIM_CACHE.move_to_end(key)
                hit = copy.deepcopy(cached)
                hit["cache_hit"] = True
                return hit

    base_flood = simulate_flood(grid, [], params, catalogue_map, rainfall_mm_hr=rainfall)
    after_flood = simulate_flood(grid, placements, params, catalogue_map, rainfall_mm_hr=rainfall)

    # Monotonicity-aligned household estimate: never exceeds baseline when drainage reduces depth
    base_mean = max(1e-6, base_flood["mean_depth_mm"])
    depth_ratio = min(1.0, after_flood["mean_depth_mm"] / base_mean)
    hh_baseline = int(grid["baseline"]["flooded_households"])
    hh_after = int(round(hh_baseline * depth_ratio))

    water_base = simulate_water_balance(grid, [], params, catalogue_map)
    water_after = simulate_water_balance(grid, placements, params, catalogue_map)

    cov_base = compute_spatial_coverage(grid, [], catalogue_map)
    cov_after = compute_spatial_coverage(grid, placements, catalogue_map)

    result = {
        "plan_hash": key,
        "ward_id": grid["ward_id"],
        "event": event,
        "label": "simulated_estimate",
        "cache_hit": False,
        "baseline": {
            "flooded_households": hh_baseline,
            "peak_depth_mm": base_flood["peak_depth_mm"],
            "mean_depth_mm": base_flood["mean_depth_mm"],
            "flooded_tiles": base_flood["flooded_tiles"],
            "water_shortage_days": water_base["water_shortage_days"],
            "households_short_of_water": water_base["households_short_of_water"],
            "lighting_pct": cov_base["lighting_pct"],
            "waste_coverage_pct": cov_base["waste_coverage_pct"],
            "canopy_pct": cov_base["canopy_pct"],
            "access_pct": cov_base["access_pct"],
        },
        "after": {
            "flooded_households": hh_after,
            "peak_depth_mm": after_flood["peak_depth_mm"],
            "mean_depth_mm": after_flood["mean_depth_mm"],
            "flooded_tiles": after_flood["flooded_tiles"],
            "water_shortage_days": water_after["water_shortage_days"],
            "households_short_of_water": water_after["households_short_of_water"],
            "water_conserved_liters": water_after["water_conserved_liters"],
            "lighting_pct": cov_after["lighting_pct"],
            "waste_coverage_pct": cov_after["waste_coverage_pct"],
            "canopy_pct": cov_after["canopy_pct"],
            "cooling_deg_c": cov_after["cooling_deg_c"],
            "waste_diverted_tonnes_yr": cov_after["waste_diverted_tonnes_yr"],
            "access_pct": cov_after["access_pct"],
            "equity_reach_pct": cov_after["equity_reach_pct"],
        },
        "replay": {
            "baseline_frames": base_flood["replay_frames"],
            "after_frames": after_flood["replay_frames"],
        },
        "assumptions": [
            "Deterministic physics-lite D8 routing (simulated estimate, not field-measured).",
            f"Design storm rainfall: {rainfall:.1f} mm/hr; Runoff coeffs from CPHEEO/IRC norms.",
            f"Dry-spell water demand: {params['water']['demand_lpcd']} LPCD over {params['water']['dry_spell_days']} days.",
        ],
    }

    with _CACHE_LOCK:
        _SIM_CACHE[key] = copy.deepcopy(result)
        _SIM_CACHE.move_to_end(key)
        while len(_SIM_CACHE) > _MAX_CACHE_ENTRIES:
            _SIM_CACHE.popitem(last=False)

    return result
