from __future__ import annotations

import math
from typing import Any


def _gini(values: list[float]) -> float:
    if not values:
        return 0.0
    nonneg = [max(0.0, float(v)) for v in values]
    total = sum(nonneg)
    if total == 0.0:
        return 0.0
    sorted_vals = sorted(nonneg)
    n = len(sorted_vals)
    weighted_sum = sum((i + 1) * val for i, val in enumerate(sorted_vals))
    gini = (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n
    return max(0.0, min(1.0, round(gini, 4)))


class ReferenceGISAdapter:
    """Deterministic reference GIS/spatial adapter awaiting Member 5 sign-off."""

    source_name = "m2-reference-gis-adapter"

    def build_ward_grid(
        self,
        ward_id: str,
        center_lat: float,
        center_lng: float,
        is_synthetic: bool = True,
    ) -> dict[str, Any]:
        width = 18
        height = 14
        seed = sum(ord(ch) for ch in ward_id)

        elevation: list[list[float]] = []
        land_use: list[list[str]] = []
        population: list[list[int]] = []
        ownership: list[list[str]] = []
        existing_assets: list[list[str]] = []

        for y in range(height):
            elev_row: list[float] = []
            land_row: list[str] = []
            pop_row: list[int] = []
            own_row: list[str] = []
            asset_row: list[str] = []

            for x in range(width):
                base_elev = 18.0 - abs(x - 10) * 0.4 - abs(y - 7) * 0.3
                basin_dip = 4.5 if (8 <= x <= 14 and 6 <= y <= 11) else 0.0
                elev = max(4.0, round((base_elev - basin_dip + ((x + y + seed) % 3) * 0.4), 1))

                is_main_road = y == 5 or x == 6
                is_building = not is_main_road and (
                    (2 <= x <= 4 and 2 <= y <= 3)
                    or (8 <= x <= 10 and 2 <= y <= 3)
                    or (2 <= x <= 4 and 8 <= y <= 10)
                    or (13 <= x <= 15 and 2 <= y <= 4)
                )
                is_private_yard = (
                    not is_main_road and not is_building and ((x == 5 and 2 <= y <= 4) or (x == 12 and 2 <= y <= 4))
                )
                is_steep = x <= 1 and y <= 2

                if is_main_road:
                    tile_land = "road"
                elif is_building:
                    tile_land = "building"
                elif elev < 11.5:
                    tile_land = "flood_basin"
                elif x >= 14 and y >= 8:
                    tile_land = "park"
                else:
                    tile_land = "grass"

                tile_own = "private" if (is_building or is_private_yard) else "public"
                asset = ""
                if x == 7 and y == 5:
                    asset = "light"
                elif x == 15 and y == 9:
                    asset = "tree"
                elif x == 9 and y == 6:
                    asset = "drain"

                elev_row.append(round(elev + 9.0, 1) if is_steep else elev)
                land_row.append(tile_land)
                pop_row.append(42 if is_building else (18 if tile_land == "flood_basin" else 8))
                own_row.append(tile_own)
                asset_row.append(asset)

            elevation.append(elev_row)
            land_use.append(land_row)
            population.append(pop_row)
            ownership.append(own_row)
            existing_assets.append(asset_row)

        lat_span = height * 0.00018
        lng_span = width * 0.00018

        return {
            "ward_id": ward_id,
            "tile_size_meters": 10,
            "width": width,
            "height": height,
            "is_synthetic": is_synthetic,
            "grid_version": "m5-ref-grid-0.1.0",
            "geo_bounds": {
                "south": round(center_lat - lat_span / 2, 6),
                "north": round(center_lat + lat_span / 2, 6),
                "west": round(center_lng - lng_span / 2, 6),
                "east": round(center_lng + lng_span / 2, 6),
            },
            "layers": {
                "elevation": elevation,
                "land_use": land_use,
                "population": population,
                "ownership": ownership,
                "existing_assets": existing_assets,
            },
        }

    def validate_tile_placement(
        self,
        grid: dict[str, Any],
        item: dict[str, Any],
        x: int,
        y: int,
        other_placements: list[dict[str, Any]],
    ) -> dict[str, Any]:
        width = grid["width"]
        height = grid["height"]
        tile_size = grid["tile_size_meters"]
        layers = grid["layers"]
        rules = item["placement_rules"]
        item_id = item["id"]

        if x < 0 or y < 0 or x >= width or y >= height:
            return {"x": x, "y": y, "intervention_id": item_id, "valid": False, "reason": "Outside ward boundary"}

        ownership = layers["ownership"][y][x]
        land_use = layers["land_use"][y][x]
        existing_asset = layers["existing_assets"][y][x]

        if rules.get("public_land_only", True) and ownership != "public":
            return {
                "x": x,
                "y": y,
                "intervention_id": item_id,
                "valid": False,
                "reason": "Private land — public land only",
            }

        disallow_br = rules.get("disallow_on_buildings_or_roads", True)
        if disallow_br and land_use in ("building", "road"):
            return {"x": x, "y": y, "intervention_id": item_id, "valid": False, "reason": f"Cannot place on {land_use}"}
        if not disallow_br and land_use == "building":
            return {"x": x, "y": y, "intervention_id": item_id, "valid": False, "reason": "Cannot place on building"}

        if existing_asset:
            return {
                "x": x,
                "y": y,
                "intervention_id": item_id,
                "valid": False,
                "reason": f"Tile already has {existing_asset}",
            }

        elev = layers["elevation"][y][x]
        right_elev = layers["elevation"][y][x + 1] if x + 1 < width else elev
        down_elev = layers["elevation"][y + 1][x] if y + 1 < height else elev
        max_drop = max(abs(elev - right_elev), abs(elev - down_elev))
        slope_pct = (max_drop / max(1, tile_size)) * 100.0
        if slope_pct > float(rules.get("max_slope_percent", 15)):
            return {
                "x": x,
                "y": y,
                "intervention_id": item_id,
                "valid": False,
                "reason": f"Slope too steep ({round(slope_pct)}%)",
            }

        if any(p["x"] == x and p["y"] == y for p in other_placements):
            return {"x": x, "y": y, "intervention_id": item_id, "valid": False, "reason": "Tile already occupied"}

        min_dist = int(rules.get("min_distance_meters", 0))
        if min_dist > tile_size:
            min_tiles = min_dist / tile_size
            if any(
                p["intervention_id"] == item_id and math.hypot(p["x"] - x, p["y"] - y) < min_tiles
                for p in other_placements
            ):
                return {
                    "x": x,
                    "y": y,
                    "intervention_id": item_id,
                    "valid": False,
                    "reason": f"Minimum {min_dist}m spacing required",
                }

        return {"x": x, "y": y, "intervention_id": item_id, "valid": True, "reason": "Valid public land"}

    def validate_plan(
        self,
        grid: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        budget_pool: str,
        budget_limit_inr: int,
        placements: list[dict[str, Any]],
    ) -> dict[str, Any]:
        gate_failures: list[str] = []
        missing_dependencies: list[str] = []
        placement_results: list[dict[str, Any]] = []

        if not placements:
            gate_failures.append("Add at least one intervention before submitting.")

        present_ids = {p["intervention_id"] for p in placements}
        total_cost_inr = 0

        for idx, placement in enumerate(placements):
            item_id = placement["intervention_id"]
            item = catalogue_by_id.get(item_id)
            if item is None:
                gate_failures.append(f"Unknown intervention: {item_id}")
                placement_results.append(
                    {
                        "x": placement["x"],
                        "y": placement["y"],
                        "intervention_id": item_id,
                        "valid": False,
                        "reason": "Unknown intervention",
                    }
                )
                continue

            total_cost_inr += int(item["cost_inr"])

            allowed_pools = item.get("allowed_pools") or ["municipal", "csr"]
            if budget_pool not in allowed_pools:
                gate_failures.append(f"{item['name']} is not eligible for the {budget_pool} budget pool.")

            for dep in item.get("dependencies") or []:
                if dep not in present_ids:
                    msg = f"{item['name']} requires {dep} in the same plan."
                    if msg not in missing_dependencies:
                        missing_dependencies.append(msg)
                        gate_failures.append(f"Missing dependency: {msg}")

            others = [p for i, p in enumerate(placements) if i != idx]
            res = self.validate_tile_placement(grid, item, placement["x"], placement["y"], others)
            placement_results.append(res)
            if not res["valid"]:
                gate_failures.append(f"Tile ({placement['x']}, {placement['y']}) {item['name']}: {res['reason']}")

        if total_cost_inr > budget_limit_inr:
            gate_failures.append(
                f"Total cost Rs {total_cost_inr / 100000:.2f} lakh exceeds {budget_pool} budget "
                f"(Rs {budget_limit_inr / 100000:.2f} lakh)."
            )

        return {
            "valid": len(gate_failures) == 0,
            "total_cost_inr": int(total_cost_inr),
            "budget_limit_inr": int(budget_limit_inr),
            "gate_failures": gate_failures,
            "missing_dependencies": missing_dependencies,
            "placement_results": placement_results,
            "validator_source": self.source_name,
        }

    def compute_fairness_metrics(
        self,
        wards: list[dict[str, Any]],
        ward_allocations: dict[str, int],
        funded_counts: dict[str, int],
        submitted_counts: dict[str, int],
        benefited_by_ward: dict[str, int],
        high_need_threshold: float = 0.80,
    ) -> dict[str, Any]:
        total_spend = sum(ward_allocations.values())
        sorted_spends = sorted(ward_allocations.values(), reverse=True)
        top_two_share = (sum(sorted_spends[:2]) / total_spend) if total_spend > 0 else 0.0

        ward_breakdown: list[dict[str, Any]] = []
        coverage_ratios: list[float] = []
        high_need_unfunded: list[str] = []
        warnings: list[str] = []

        for ward in wards:
            wid = ward["id"]
            need = float(ward["need_index"])
            alloc = int(ward_allocations.get(wid, 0))
            funded = int(funded_counts.get(wid, 0))
            submitted = int(submitted_counts.get(wid, 0))
            households = int(ward["households"])
            benefited = int(benefited_by_ward.get(wid, 0))
            budget_base = max(1, int(ward["municipal_budget_inr"]))
            raw_coverage = alloc / budget_base
            need_coverage_ratio = round(raw_coverage / max(0.1, need), 3)
            coverage_ratios.append(need_coverage_ratio)

            if need >= high_need_threshold and funded == 0:
                high_need_unfunded.append(wid)
                warnings.append(f"High-need ward {ward['name']} (need {need:.2f}) currently has zero funded plans.")

            ward_breakdown.append(
                {
                    "ward_id": wid,
                    "ward_name": ward["name"],
                    "need_index": need,
                    "allocated_inr": alloc,
                    "funded_plans_count": funded,
                    "submitted_plans_count": submitted,
                    "need_coverage_ratio": need_coverage_ratio,
                    "households": households,
                    "estimated_households_benefited": benefited,
                }
            )

        if total_spend > 0 and top_two_share > 0.65:
            warnings.append(
                f"Budget concentration warning: top 2 wards hold {top_two_share * 100:.1f}% of allocated funds."
            )

        return {
            "gini_of_coverage": _gini(coverage_ratios),
            "top_two_wards_spend_share": round(top_two_share, 4),
            "high_need_wards_without_funded_plans": high_need_unfunded,
            "warnings": warnings,
            "ward_breakdown": ward_breakdown,
            "is_simulated_estimate": True,
            "adapter_status": "reference_fallback_awaiting_m5",
        }
