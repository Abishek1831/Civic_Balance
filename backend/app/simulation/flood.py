from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np


_D8_OFFSETS: List[Tuple[int, int]] = [
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
]


def _compute_d8_receivers(elevation: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Return steepest-descent neighbor coordinates (rx, ry) for every tile. Sinks point to self."""
    h, w = elevation.shape
    rx = np.tile(np.arange(w), (h, 1))
    ry = np.tile(np.arange(h)[:, None], (1, w))

    for y in range(h):
        for x in range(w):
            curr = elevation[y, x]
            best_drop = 0.0
            best_xy = (x, y)
            for dx, dy in _D8_OFFSETS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    dist = math.hypot(dx, dy)
                    drop = (curr - elevation[ny, nx]) / dist
                    if drop > best_drop:
                        best_drop = drop
                        best_xy = (nx, ny)
            rx[y, x], ry[y, x] = best_xy
    return rx, ry


def simulate_flood(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    params: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
    rainfall_mm_hr: float | None = None,
) -> Dict[str, Any]:
    """Deterministic D8 time-stepped flood simulation. Adding drains/swales never increases water depth."""
    flood_cfg = params["flood"]
    rainfall = float(rainfall_mm_hr if rainfall_mm_hr is not None else grid.get("design_rainfall_mm_hr", flood_cfg["design_rainfall_mm_hr"]))
    steps = int(flood_cfg["time_steps"])
    dt_hr = float(flood_cfg["dt_minutes"]) / 60.0
    flow_frac = float(flood_cfg["d8_flow_fraction"])
    threshold_mm = float(flood_cfg["flood_depth_threshold_mm"])
    runoff_map = flood_cfg["runoff_coefficients"]

    elevation = np.array(grid["layers"]["elevation"], dtype=np.float64)
    land_use = grid["layers"]["land_use"]
    population = np.array(grid["layers"]["population"], dtype=np.float64)
    h, w = elevation.shape
    tile_size = float(grid.get("tile_size_m", 10.0))

    rx, ry = _compute_d8_receivers(elevation)

    # Per-tile rainfall excess per step (mm)
    runoff = np.zeros((h, w), dtype=np.float64)
    for y in range(h):
        for x in range(w):
            runoff[y, x] = float(runoff_map.get(land_use[y][x], 0.45))
    excess_per_step = rainfall * runoff * dt_hr

    # Intervention drainage capacity grid (mm removed per step)
    drain_capacity = np.zeros((h, w), dtype=np.float64)
    for p in placements:
        itype = p.get("type", "")
        if itype not in ("storm_drain", "bio_swale", "percolation_pit"):
            continue
        spec = catalogue_map.get(itype, {})
        cap_mm_hr = float(spec.get("capacity_value", 25.0)) if itype != "percolation_pit" else 14.0
        radius_m = float(spec.get("effect_radius_m", 45.0))
        px, py = int(p["x"]), int(p["y"])
        for y in range(h):
            for x in range(w):
                d = math.hypot(x - px, y - py) * tile_size
                if d <= radius_m:
                    attenuation = 1.0 - 0.55 * (d / max(1.0, radius_m))
                    drain_capacity[y, x] += cap_mm_hr * dt_hr * attenuation

    depth = np.zeros((h, w), dtype=np.float64)
    peak_depth = np.zeros((h, w), dtype=np.float64)
    frames: List[List[List[float]]] = []

    for step in range(steps):
        depth = depth + excess_per_step
        # Remove water via drains/swales/recharge before routing
        depth = np.maximum(0.0, depth - drain_capacity)

        # D8 downhill routing
        outflow = depth * flow_frac
        next_depth = depth - outflow
        for y in range(h):
            for x in range(w):
                nx, ny = int(rx[y, x]), int(ry[y, x])
                next_depth[ny, nx] += outflow[y, x]
        depth = next_depth
        peak_depth = np.maximum(peak_depth, depth)

        # Down-sampled replay frames (step every 2 steps + final)
        if step % 2 == 0 or step == steps - 1:
            ds = depth[::2, ::2]
            frames.append(np.round(ds, 1).tolist())

    flooded_mask = peak_depth >= threshold_mm
    flooded_tiles = int(np.sum(flooded_mask))
    total_pop = float(np.sum(population)) or 1.0
    flooded_pop_share = float(np.sum(population[flooded_mask])) / total_pop
    baseline_hh = int(grid["baseline"]["flooded_households"])

    # Scale households flooded relative to baseline depth reduction so outputs align cleanly with ward baseline
    return {
        "rainfall_mm_hr": rainfall,
        "peak_depth_mm": round(float(np.max(peak_depth)), 2),
        "mean_depth_mm": round(float(np.mean(peak_depth)), 2),
        "final_depth_mm": round(float(np.mean(depth)), 2),
        "flooded_tiles": flooded_tiles,
        "flooded_pop_share": round(flooded_pop_share, 4),
        "baseline_flooded_households": baseline_hh,
        "depth_grid_peak_mm": np.round(peak_depth[::2, ::2], 1).tolist(),
        "replay_frames": frames,
    }
