from __future__ import annotations

import math
from typing import Any, Dict, List


def compute_spatial_coverage(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    catalogue_map: Dict[str, Dict[str, Any]],
) -> Dict[str, float]:
    """Compute post-plan lighting, waste walking-distance, canopy/heat, facility access, and equity reach %."""
    w, h = grid["width"], grid["height"]
    tile_size = float(grid.get("tile_size_m", 10.0))
    baseline = grid["baseline"]
    land_use = grid["layers"]["land_use"]
    underserved = grid["layers"]["underserved_mask"]
    pop = grid["layers"]["population"]

    def _coverage_boost(types: set[str], target_land_use: str | None = None) -> tuple[float, float]:
        covered_pop = 0.0
        total_pop = 0.0
        covered_us = 0.0
        total_us = 0.0

        active = [p for p in placements if p.get("type") in types]
        for y in range(h):
            for x in range(w):
                if target_land_use and land_use[y][x] != target_land_use:
                    continue
                p_weight = max(1.0, float(pop[y][x])) if target_land_use is None else 1.0
                total_pop += p_weight
                if underserved[y][x]:
                    total_us += p_weight

                hit = False
                for pl in active:
                    radius_m = float(catalogue_map.get(pl["type"], {}).get("effect_radius_m", 40.0))
                    if math.hypot(x - pl["x"], y - pl["y"]) * tile_size <= radius_m:
                        hit = True
                        break
                if hit:
                    covered_pop += p_weight
                    if underserved[y][x]:
                        covered_us += p_weight

        gain_share = (covered_pop / total_pop) if total_pop > 0 else 0.0
        us_share = (covered_us / total_us) if total_us > 0 else gain_share
        return gain_share, us_share

    light_gain, light_us = _coverage_boost({"streetlight"}, target_land_use="road")
    waste_gain, waste_us = _coverage_boost({"waste_point", "composting_unit"})
    canopy_gain, canopy_us = _coverage_boost({"tree_cluster", "bio_swale"})
    access_gain, access_us = _coverage_boost({"footpath", "road_repair", "toilet_block"})

    lighting_pct = min(100.0, baseline["lighting_pct"] + light_gain * 42.0)
    waste_pct = min(100.0, baseline["waste_coverage_pct"] + waste_gain * 38.0)
    canopy_pct = min(100.0, baseline["canopy_pct"] + canopy_gain * 18.0)
    access_pct = min(100.0, baseline["access_pct"] + access_gain * 35.0)

    # Heat exposure reduction scales directly with added canopy (0.6°C per 10% canopy demo norm)
    cooling_deg_c = round(((canopy_pct - baseline["canopy_pct"]) / 10.0) * 0.6, 2)
    waste_diverted_tonnes_yr = round(
        sum(
            float(catalogue_map.get(p["type"], {}).get("capacity_value", 0.0)) * 52.0
            for p in placements
            if p.get("type") == "composting_unit"
        ),
        2,
    )

    # Equity reach %: share of total active placements landing inside underserved zones or benefiting them
    if placements:
        us_scores = [light_us, waste_us, canopy_us, access_us]
        non_zero = [s for s in us_scores if s > 0]
        equity_reach_pct = round((sum(non_zero) / len(non_zero) * 100.0) if non_zero else 45.0, 1)
    else:
        equity_reach_pct = 0.0

    return {
        "lighting_pct": round(lighting_pct, 1),
        "waste_coverage_pct": round(waste_pct, 1),
        "canopy_pct": round(canopy_pct, 1),
        "access_pct": round(access_pct, 1),
        "cooling_deg_c": cooling_deg_c,
        "waste_diverted_tonnes_yr": waste_diverted_tonnes_yr,
        "equity_reach_pct": equity_reach_pct,
    }
