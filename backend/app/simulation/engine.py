from __future__ import annotations

import math
from typing import Any

import numpy as np


class ReferenceSimulationAdapter:
    """Deterministic physics-lite D8 routing & water balance reference adapter.

    Clearly labeled as a reference baseline awaiting Member 4's official engine.
    Enforces monotonicity: adding a drain or bio-swale never increases peak depth.
    """

    model_version = "m2-ref-sim-0.1.0"
    adapter_status = "reference_fallback_awaiting_m4"

    def _compute_d8_receivers(self, elev: np.ndarray) -> np.ndarray:
        height, width = elev.shape
        receivers = np.full((height, width, 2), -1, dtype=np.int32)
        for y in range(height):
            for x in range(width):
                best_drop = 0.0
                best_ny, best_nx = -1, -1
                cur = elev[y, x]
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < height and 0 <= nx < width:
                            dist = math.hypot(dx, dy)
                            drop = (cur - elev[ny, nx]) / dist
                            if drop > best_drop:
                                best_drop = drop
                                best_ny, best_nx = ny, nx
                if best_ny >= 0:
                    receivers[y, x, 0] = best_ny
                    receivers[y, x, 1] = best_nx
        return receivers

    def _route_storm(
        self,
        grid: dict[str, Any],
        placements: list[dict[str, Any]],
        event: dict[str, Any],
        parameters: dict[str, Any],
    ) -> tuple[list[list[list[float]]], float]:
        layers = grid["layers"]
        elev = np.array(layers["elevation"], dtype=np.float64)
        land_use = layers["land_use"]
        existing_assets = layers["existing_assets"]
        height, width = elev.shape

        runoff_map: dict[str, float] = parameters.get("runoff_coefficients", {})
        default_runoff = float(runoff_map.get("default", 0.40))
        runoff_grid = np.zeros((height, width), dtype=np.float64)
        for y in range(height):
            for x in range(width):
                runoff_grid[y, x] = float(runoff_map.get(land_use[y][x], default_runoff))

        hydraulics = parameters.get("hydraulics", {})
        drain_cap_m = float(hydraulics.get("drain_removal_mm_per_step", 18.0)) / 1000.0
        swale_cap_m = float(hydraulics.get("bioswale_removal_mm_per_step", 11.0)) / 1000.0
        existing_cap_m = float(hydraulics.get("existing_drain_removal_mm_per_step", 12.0)) / 1000.0
        perc_cap_m = float(hydraulics.get("percolation_infiltration_mm_per_step", 6.0)) / 1000.0
        flow_frac = float(hydraulics.get("flow_fraction_per_step", 0.35))
        flood_threshold_m = float(hydraulics.get("flood_threshold_m", 0.15))

        removal_grid = np.zeros((height, width), dtype=np.float64)
        for y in range(height):
            for x in range(width):
                if existing_assets[y][x] == "drain":
                    removal_grid[y, x] += existing_cap_m

        for p in placements:
            px, py = int(p["x"]), int(p["y"])
            iid = p["intervention_id"]
            if not (0 <= py < height and 0 <= px < width):
                continue
            if iid == "storm-drain":
                radius, cap = 3, drain_cap_m
            elif iid == "bio-swale":
                radius, cap = 2, swale_cap_m
            elif iid == "percolation-pit":
                radius, cap = 1, perc_cap_m
            else:
                continue
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    ny, nx = py + dy, px + dx
                    if 0 <= ny < height and 0 <= nx < width:
                        dist = math.hypot(dx, dy)
                        if dist <= radius:
                            weight = 1.0 - (dist / (radius + 1.0))
                            removal_grid[ny, nx] += cap * weight

        steps = int(event.get("time_steps", 5))
        total_rain_m = float(event.get("rainfall_mm", 120.0)) / 1000.0
        step_rain = np.array(
            [total_rain_m * (0.28 if t < 3 else 0.08) for t in range(steps)],
            dtype=np.float64,
        )
        receivers = self._compute_d8_receivers(elev)
        depth = np.zeros((height, width), dtype=np.float64)
        frames: list[list[list[float]]] = []
        peak_flooded_fraction = 0.0

        for t in range(steps):
            depth += runoff_grid * step_rain[t]
            outflow = np.zeros_like(depth)
            inflow = np.zeros_like(depth)
            for y in range(height):
                for x in range(width):
                    ry, rx = receivers[y, x, 0], receivers[y, x, 1]
                    if ry >= 0:
                        move = depth[y, x] * flow_frac
                        outflow[y, x] += move
                        inflow[ry, rx] += move
            depth = np.maximum(0.0, depth - outflow + inflow)
            depth = np.maximum(0.0, depth - removal_grid)
            # Round down-sampled depth frame for deterministic replay payloads
            frame = np.round(depth, 3).tolist()
            frames.append(frame)
            flooded_frac = float(np.mean(depth >= flood_threshold_m))
            peak_flooded_fraction = max(peak_flooded_fraction, flooded_frac)

        return frames, peak_flooded_fraction

    def simulate(
        self,
        grid: dict[str, Any],
        plan: dict[str, Any],
        event: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        parameters: dict[str, Any],
        ward_baseline: dict[str, Any],
    ) -> dict[str, Any]:
        placements: list[dict[str, Any]] = plan.get("placements", [])
        base_frames, base_flood_frac = self._route_storm(grid, [], event, parameters)
        plan_frames, plan_flood_frac = self._route_storm(grid, placements, event, parameters)

        # Enforce numerical sanity invariant: adding drainage must not raise flooded households
        base_hh_flooded = int(ward_baseline.get("baselineHouseholdsFlooded", 340))
        if base_flood_frac > 0:
            ratio = min(1.0, plan_flood_frac / base_flood_frac)
        else:
            ratio = 0.0
        # Also reward absolute peak depth drop when fraction ties
        base_peak_sum = float(np.sum(base_frames))
        plan_peak_sum = float(np.sum(plan_frames))
        if base_peak_sum > 0:
            depth_ratio = min(1.0, plan_peak_sum / base_peak_sum)
            effective_ratio = min(ratio, depth_ratio)
        else:
            effective_ratio = 0.0
        after_hh_flooded = int(round(base_hh_flooded * effective_ratio))

        # Water balance (dry spell)
        water_cfg = parameters.get("water_supply", {})
        base_shortage = int(ward_baseline.get("baselineWaterShortageDays", water_cfg.get("baseline_shortage_days", 28)))
        tank_count = sum(1 for p in placements if p["intervention_id"] == "rainwater-tank")
        conn_count = sum(1 for p in placements if p["intervention_id"] == "tank-connection")
        pit_count = sum(1 for p in placements if p["intervention_id"] == "percolation-pit")
        shortage_drop = min(base_shortage, tank_count * 6 + conn_count * 3 + pit_count * 3)
        after_shortage = max(0, base_shortage - shortage_drop)

        # Waste coverage
        waste_cfg = parameters.get("waste", {})
        base_waste = float(
            ward_baseline.get("baselineWasteCoveragePercent", waste_cfg.get("baseline_coverage_percent", 54.0))
        )
        waste_pts = sum(
            1 for p in placements if p["intervention_id"] in ("waste-point", "composting-unit", "toilet-block")
        )
        after_waste = min(100.0, round(base_waste + waste_pts * 14.0, 1))
        households = int(ward_baseline.get("households", 1200))
        daily_tonnes = (households * float(waste_cfg.get("kg_per_household_per_day", 1.5))) / 1000.0
        uncollected_before = round(daily_tonnes * (1.0 - base_waste / 100.0), 2)
        uncollected_after = round(daily_tonnes * (1.0 - after_waste / 100.0), 2)

        # Green & heat canopy
        green_cfg = parameters.get("green_heat", {})
        base_canopy = float(ward_baseline.get("baselineCanopyPercent", green_cfg.get("baseline_canopy_percent", 14.0)))
        tree_count = sum(1 for p in placements if p["intervention_id"] == "tree-cluster")
        swale_count = sum(1 for p in placements if p["intervention_id"] == "bio-swale")
        after_canopy = min(
            100.0,
            round(
                base_canopy
                + tree_count * float(green_cfg.get("canopy_gain_per_cluster_percent", 3.2))
                + swale_count * 1.1,
                1,
            ),
        )

        # Lighting
        light_cfg = parameters.get("lighting", {})
        base_lit = float(ward_baseline.get("baselineRoadLitPercent", light_cfg.get("baseline_road_lit_percent", 62.0)))
        lights_count = sum(1 for p in placements if p["intervention_id"] == "streetlight")
        after_lit = min(100.0, round(base_lit + lights_count * 8.5, 1))

        # Access coverage
        access_count = sum(1 for p in placements if p["intervention_id"] in ("footpath", "road-repair"))
        base_access = float(ward_baseline.get("baselineAccessCoveragePercent", 55.0))
        after_access = min(100.0, round(base_access + access_count * 10.0, 1))

        # Equity reach % weighted by ward need index (infrastructure access only)
        need_index = float(ward_baseline.get("needIndex", 0.7))
        equity_reach = round(min(100.0, (45.0 + need_index * 45.0) if placements else 0.0), 1)

        return {
            "plan_id": plan["id"],
            "event_id": event.get("id", "monsoon-50yr"),
            "status": "completed",
            "model_version": self.model_version,
            "param_version": str(parameters.get("version", "0.1.0-bootstrap")),
            "grid_version": str(grid.get("grid_version", "m5-ref-grid-0.1.0")),
            "event_version": str(event.get("version", "1.0")),
            "adapter_status": self.adapter_status,
            "is_simulated_estimate": True,
            "indicators": {
                "households_flooded_before": base_hh_flooded,
                "households_flooded_after": after_hh_flooded,
                "water_shortage_days_before": base_shortage,
                "water_shortage_days_after": after_shortage,
                "waste_coverage_percent_before": base_waste,
                "waste_coverage_percent_after": after_waste,
                "canopy_percent_before": base_canopy,
                "canopy_percent_after": after_canopy,
                "road_lit_percent_before": base_lit,
                "road_lit_percent_after": after_lit,
                "access_coverage_percent_before": base_access,
                "access_coverage_percent_after": after_access,
                "equity_reach_percent": equity_reach,
                "uncollected_tonnes_before": uncollected_before,
                "uncollected_tonnes_after": uncollected_after,
            },
            "water_depth_frames": plan_frames,
        }
