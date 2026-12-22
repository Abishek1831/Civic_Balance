from __future__ import annotations

import math
from typing import Any, Dict, List


def _distance_m(x1: int, y1: int, x2: int, y2: int, tile_size_m: float) -> float:
    return math.hypot(x1 - x2, y1 - y2) * tile_size_m


def validate_placement(
    grid: Dict[str, Any],
    placement: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
    other_placements: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """Validate a single intervention placement against public-land, slope, land-use, and distance rules."""
    reasons: List[str] = []
    itype = placement.get("type", "")
    x = int(placement.get("x", -1))
    y = int(placement.get("y", -1))

    if itype not in catalogue_map:
        return {"valid": False, "reasons": [f"Unknown intervention type: '{itype}'"], "placement": placement}

    spec = catalogue_map[itype]
    rules = spec.get("placement_rules", {})
    w, h = grid["width"], grid["height"]
    tile_size = float(grid.get("tile_size_m", 10.0))

    if not (0 <= x < w and 0 <= y < h):
        return {
            "valid": False,
            "reasons": [f"Tile ({x}, {y}) is outside ward bounds ({w}x{h})."],
            "placement": placement,
        }

    land_use = grid["layers"]["land_use"][y][x]
    ownership = grid["layers"]["ownership"][y][x]
    slope = float(grid["layers"]["slope_pct"][y][x])

    if rules.get("public_land_only", True) and ownership != "public":
        reasons.append(f"Private land at ({x}, {y}): {spec['name']} requires public land.")

    forbidden = set(rules.get("forbidden_land_use", []))
    if land_use in forbidden:
        reasons.append(f"Illegal land use '{land_use}' at ({x}, {y}) for {spec['name']}.")

    max_slope = float(rules.get("max_slope_pct", 100.0))
    if slope > max_slope:
        reasons.append(f"Slope {slope:.1f}% exceeds maximum {max_slope:.1f}% for {spec['name']}.")

    # Minimum distance checks against water body tiles and other placements
    min_dists = rules.get("min_distance_m", {}) or {}
    if "water_body" in min_dists:
        req = float(min_dists["water_body"])
        for ty in range(h):
            for tx in range(w):
                if grid["layers"]["land_use"][ty][tx] == "water_body":
                    d = _distance_m(x, y, tx, ty, tile_size)
                    if d < req:
                        reasons.append(
                            f"Too close to water body ({d:.0f}m < minimum {req:.0f}m required)."
                        )
                        break
            else:
                continue
            break

    for other in (other_placements or []):
        if other is placement:
            continue
        otype = other.get("type", "")
        ox, oy = int(other.get("x", -1)), int(other.get("y", -1))
        if ox == x and oy == y:
            reasons.append(f"Tile ({x}, {y}) already occupied by '{otype}'.")
        if otype in min_dists:
            req = float(min_dists[otype])
            d = _distance_m(x, y, ox, oy, tile_size)
            if d < req:
                reasons.append(
                    f"Too close to {otype} at ({ox}, {oy}) ({d:.0f}m < minimum {req:.0f}m)."
                )

    return {"valid": len(reasons) == 0, "reasons": reasons, "placement": placement}


def validate_plan_placements(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    catalogue_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Validate all placements in a plan plus inter-intervention dependencies."""
    results = []
    all_errors: List[str] = []
    placed_types = {p.get("type") for p in placements}

    for p in placements:
        res = validate_placement(grid, p, catalogue_map, other_placements=placements)
        results.append(res)
        if not res["valid"]:
            all_errors.extend(res["reasons"])

    # Check hard dependencies (e.g., composting_unit requires waste_point)
    missing_deps: List[str] = []
    for p in placements:
        itype = p.get("type", "")
        spec = catalogue_map.get(itype)
        if not spec:
            continue
        dep = spec.get("placement_rules", {}).get("requires_dependency")
        if dep and dep not in placed_types:
            msg = f"{spec['name']} requires '{dep}' in the same plan."
            if msg not in missing_deps:
                missing_deps.append(msg)

    return {
        "valid": len(all_errors) == 0 and len(missing_deps) == 0,
        "placement_results": results,
        "errors": all_errors,
        "missing_dependencies": missing_deps,
    }
