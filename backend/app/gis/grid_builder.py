from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from shapely.geometry import Point, shape


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "data"


def load_ward_meta() -> Dict[str, Any]:
    return json.loads((DATA_DIR / "synthetic_wards_meta.json").read_text(encoding="utf-8"))


def load_wards_geojson() -> Dict[str, Any]:
    return json.loads((DATA_DIR / "synthetic_wards.geojson").read_text(encoding="utf-8"))


def find_ward_for_point(lon: float, lat: float) -> str | None:
    """Return ward_id containing (lon, lat) in EPSG:4326, or None if outside all wards."""
    pt = Point(lon, lat)
    fc = load_wards_geojson()
    for feat in fc["features"]:
        geom = shape(feat["geometry"])
        if geom.contains(pt) or geom.touches(pt):
            return feat["id"]
    return None


def build_ward_grid(ward_id: str, width: int = 24, height: int = 16, tile_size_m: float = 10.0) -> Dict[str, Any]:
    """Deterministically build a synthetic 2D ward tile grid (elevation, slope, land_use, ownership, pop, assets)."""
    meta = load_ward_meta()
    ward = next((w for w in meta["wards"] if w["id"] == ward_id), None)
    if ward is None:
        raise KeyError(f"Unknown ward_id: {ward_id}")

    seed = abs(hash(ward_id)) % 10000
    rng = np.random.default_rng(seed=100 + int(ward_id.split("-")[-1]))

    # Terrain elevation (meters): gently sloping toward a central low corridor around y=8..10
    real_grid_path = DATA_DIR / "ward_174_real_grid.json"
    is_real_ward = not bool(ward.get("synthetic", True)) and real_grid_path.exists()

    if is_real_ward:
        real_data = json.loads(real_grid_path.read_text(encoding="utf-8"))
        elevation = np.array(real_data["elevation"], dtype=float)
        fc = load_wards_geojson()
        ward_feat = next((f for f in fc["features"] if f["id"] == ward_id), None)
        ward_geom = shape(ward_feat["geometry"]) if ward_feat else None
        west, south, east, north = ward["bounds"]
        lat_step = (north - south) / height
        lng_step = (east - west) / width
    else:
        xs = np.linspace(0.0, 1.0, width)
        ys = np.linspace(0.0, 1.0, height)
        xx, yy = np.meshgrid(xs, ys)

        # Lowland basin wards have deeper central depression
        basin_depth = 2.6 if ward["primary_issue"] in ("flooding", "underserved") else 1.2
        elevation = (
            10.0
            + 3.0 * np.abs(yy - 0.56) * basin_depth
            + 1.4 * (1.0 - xx)
            + 0.35 * np.sin(xx * np.pi * 2.0) * np.cos(yy * np.pi)
        )
        elevation = np.round(elevation, 2)
        ward_geom = None
        west = south = east = north = lat_step = lng_step = 0.0

    # Compute slope % between adjacent tiles
    dy, dx = np.gradient(elevation, tile_size_m)
    slope_pct = np.round(np.sqrt(dx**2 + dy**2) * 100.0, 2)

    land_use: List[List[str]] = []
    ownership: List[List[str]] = []
    population: List[List[int]] = []
    existing_assets: List[Dict[str, Any]] = []
    underserved_mask: List[List[bool]] = []
    canopy_pct: List[List[float]] = []

    hh_per_tile = ward["households"] / (width * height)
    for y in range(height):
        lu_row, own_row, pop_row, us_row, can_row = [], [], [], [], []
        for x in range(width):
            if is_real_ward and ward_geom is not None:
                tile_lat = north - (y + 0.5) * lat_step
                tile_lng = west + (x + 0.5) * lng_step
                inside_ward = ward_geom.contains(Point(tile_lng, tile_lat))
                elev_m = float(elevation[y, x])
                if y == 7 or (x == 11 and 2 <= y <= 13):
                    lu, own = "road", "public"
                elif not inside_ward:
                    lu, own = "private", "private"
                elif elev_m <= 6.0 and not (x in (5, 14, 16) and y == 11):
                    lu, own = "water_body", "public"
                elif elev_m >= 16.0:
                    lu, own = "park", "public"
                elif (2 <= x <= 4 and 4 <= y <= 5) or (16 <= x <= 19 and 3 <= y <= 5):
                    lu, own = "building", "private"
                else:
                    lu, own = "open_public", "public"
            # Main road spine along y=7, secondary road along x=11
            elif y == 7 or (x == 11 and 2 <= y <= 13):
                lu = "road"
                own = "public"
            # Small park pocket
            elif 1 <= x <= 4 and 1 <= y <= 3:
                lu = "park"
                own = "public"
            # Small water body corner for buffer-distance tests
            elif x >= 21 and y >= 13:
                lu = "water_body"
                own = "public"
            # Private building clusters
            elif (2 <= x <= 4 and 4 <= y <= 5) or (16 <= x <= 19 and 3 <= y <= 5) or (1 <= x <= 3 and 10 <= y <= 12):
                lu = "building"
                own = "private"
            # Outer residential private plots
            elif (y in (0, height - 1) and x % 3 == 0) or (x in (0, width - 1) and y % 4 == 0):
                lu = "private"
                own = "private"
            else:
                lu = "open_public"
                own = "public"

            # Population density heavier near residential/road edges
            if lu == "water_body":
                pop = 0
            elif lu == "building":
                pop = int(round(hh_per_tile * 2.5))
            elif lu == "road":
                pop = int(round(hh_per_tile * 0.4))
            else:
                pop = int(round(hh_per_tile * (0.8 + 0.5 * float(rng.random()))))

            # Underserved households concentrated on east/south tiles for equity tracking
            is_underserved = (ward["is_high_need"] and (x >= width // 2 or y >= height // 2)) or (
                not ward["is_high_need"] and x >= 18 and y >= 9
            )

            base_canopy = float(ward["baseline_canopy_pct"])
            tile_canopy = base_canopy * (2.5 if lu == "park" else (0.3 if lu in ("road", "building") else 0.8))

            lu_row.append(lu)
            own_row.append(own)
            pop_row.append(pop)
            us_row.append(bool(is_underserved))
            can_row.append(round(min(100.0, tile_canopy), 1))

        land_use.append(lu_row)
        ownership.append(own_row)
        population.append(pop_row)
        underserved_mask.append(us_row)
        canopy_pct.append(can_row)

    # Seed a few existing assets for realism
    existing_assets.append({"type": "streetlight", "x": 3, "y": 7})
    existing_assets.append({"type": "waste_point", "x": 18, "y": 7})

    return {
        "ward_id": ward["id"],
        "code": ward["code"],
        "name": ward["name"],
        "name_ta": ward["name_ta"],
        "primary_issue": ward["primary_issue"],
        "is_high_need": ward["is_high_need"],
        "need_index": ward["need_index"],
        "synthetic": bool(ward.get("synthetic", True)),
        "tile_size_m": tile_size_m,
        "width": width,
        "height": height,
        "population_total": ward["population"],
        "households_total": ward["households"],
        "ward_budget_inr": ward["ward_budget_inr"],
        "csr_pool_inr": ward["csr_pool_inr"],
        "design_rainfall_mm_hr": ward["design_rainfall_mm_hr"],
        "baseline": {
            "flooded_households": ward["baseline_flooded_hh"],
            "water_shortage_days": ward["baseline_water_shortage_days"],
            "waste_coverage_pct": ward["baseline_waste_coverage_pct"],
            "canopy_pct": ward["baseline_canopy_pct"],
            "lighting_pct": ward["baseline_lighting_pct"],
            "access_pct": ward["baseline_access_pct"],
        },
        "layers": {
            "elevation": elevation.tolist(),
            "slope_pct": slope_pct.tolist(),
            "land_use": land_use,
            "ownership": ownership,
            "population": population,
            "underserved_mask": underserved_mask,
            "canopy_pct": canopy_pct,
        },
        "existing_assets": existing_assets,
        "bounds": ward["bounds"],
    }
