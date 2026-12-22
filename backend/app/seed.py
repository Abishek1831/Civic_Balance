"""Idempotent seed script for PostgreSQL or in-memory verification."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict

from shapely.geometry import shape
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app.config import DATABASE_URL, ROOT_DIR, STORAGE_MODE
from backend.app.gis.grid_builder import load_wards_geojson
from backend.app.models import (
    Base,
    Budget,
    CatalogueItem,
    Comment,
    CouncilReview,
    Plan,
    Role,
    Score,
    Simulation,
    User,
)
from backend.app.store import store


ROLE_DESCRIPTIONS: Dict[str, str] = {
    "resident": "Ward resident submitting and endorsing participatory budget plans",
    "municipal": "Municipal officer reviewing plans and logging budget decisions",
    "analyst": "Urban/hydraulic analyst running scenario optimizations",
    "youth_council": "Youth Climate Council member submitting climate reviews",
}


def _sqlalchemy_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def _seed_postgres() -> None:
    """Create schema if needed and idempotently seed all PostgreSQL & PostGIS tables."""
    engine = create_engine(_sqlalchemy_url(DATABASE_URL), future=True)

    schema_sql = (ROOT_DIR / "backend" / "app" / "gis" / "schema_postgis.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        for stmt in schema_sql.split(";"):
            lines = [ln for ln in stmt.splitlines() if ln.strip() and not ln.strip().startswith("--")]
            cleaned = "\n".join(lines).strip()
            if cleaned:
                conn.execute(text(cleaned))

    Base.metadata.create_all(bind=engine)

    geojson = load_wards_geojson()
    geom_by_ward = {feat["id"]: feat["geometry"] for feat in geojson["features"]}

    with Session(engine) as session:
        for role_name, desc in ROLE_DESCRIPTIONS.items():
            session.merge(Role(name=role_name, description=desc))

        for user in store.users.values():
            session.merge(
                User(
                    id=user["id"],
                    name=user["name"],
                    email=user["email"],
                    role=user["role"],
                    password_hash=user["password_hash"],
                )
            )

        session.merge(
            Budget(id="budget-city-municipal", ward_id=None, pool="municipal", amount_inr=store.city_budget_inr)
        )
        session.merge(
            Budget(id="budget-city-csr", ward_id=None, pool="csr_climate", amount_inr=store.city_csr_pool_inr)
        )

        for item in store.catalogue_map.values():
            session.merge(
                CatalogueItem(
                    id=item["id"],
                    name=item["name"],
                    name_ta=item.get("name_ta"),
                    category=item["category"],
                    cost_inr=int(item["cost_inr"]),
                    build_time_days=int(item["build_time_days"]),
                    effect_radius_m=float(item["effect_radius_m"]),
                    capacity_value=float(item["capacity_value"]),
                    placement_rules=item["placement_rules"],
                )
            )

        for ward in store.wards:
            wid = ward["id"]
            geom_json = json.dumps(geom_by_ward[wid])
            session.execute(
                text(
                    """
                    INSERT INTO wards (
                        id, code, name, name_ta, primary_issue, is_high_need,
                        need_index, population, households, ward_budget_inr,
                        csr_pool_inr, synthetic, geom
                    )
                    VALUES (
                        :id, :code, :name, :name_ta, :primary_issue, :is_high_need,
                        :need_index, :population, :households, :ward_budget_inr,
                        :csr_pool_inr, :synthetic,
                        ST_SetSRID(ST_Multi(ST_GeomFromGeoJSON(:geom_json)), 4326)
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        code = EXCLUDED.code,
                        name = EXCLUDED.name,
                        name_ta = EXCLUDED.name_ta,
                        primary_issue = EXCLUDED.primary_issue,
                        is_high_need = EXCLUDED.is_high_need,
                        need_index = EXCLUDED.need_index,
                        population = EXCLUDED.population,
                        households = EXCLUDED.households,
                        ward_budget_inr = EXCLUDED.ward_budget_inr,
                        csr_pool_inr = EXCLUDED.csr_pool_inr,
                        synthetic = EXCLUDED.synthetic,
                        geom = EXCLUDED.geom
                    """
                ),
                {
                    "id": wid,
                    "code": ward["code"],
                    "name": ward["name"],
                    "name_ta": ward.get("name_ta"),
                    "primary_issue": ward["primary_issue"],
                    "is_high_need": bool(ward["is_high_need"]),
                    "need_index": float(ward["need_index"]),
                    "population": int(ward["population"]),
                    "households": int(ward["households"]),
                    "ward_budget_inr": int(ward["ward_budget_inr"]),
                    "csr_pool_inr": int(ward.get("csr_pool_inr", 0)),
                    "synthetic": bool(ward.get("synthetic", True)),
                    "geom_json": geom_json,
                },
            )
            session.merge(
                Budget(
                    id=f"budget-{wid}-municipal",
                    ward_id=wid,
                    pool="municipal",
                    amount_inr=int(ward["ward_budget_inr"]),
                )
            )
            session.merge(
                Budget(
                    id=f"budget-{wid}-csr",
                    ward_id=wid,
                    pool="csr_climate",
                    amount_inr=int(ward.get("csr_pool_inr", 0)),
                )
            )

        session.flush()

        for plan in store.plans.values():
            pid = plan["id"]
            wid = plan["ward_id"]
            session.merge(
                Plan(
                    id=pid,
                    ward_id=wid,
                    title=plan["title"],
                    description=plan.get("description", ""),
                    author_id=plan.get("author_id"),
                    budget_pool=plan.get("budget_pool", "municipal"),
                    status=plan.get("status", "draft"),
                    version=int(plan.get("version", 1)),
                    total_cost_inr=int(plan["total_cost_inr"]),
                    support_votes=int(plan.get("support_votes", 0)),
                    forked_from=plan.get("forked_from"),
                )
            )
            session.flush()

            sim = plan["simulation"]
            session.merge(
                Simulation(
                    id=f"sim-{pid}",
                    plan_id=pid,
                    plan_hash=sim.get("plan_hash", pid)[:32],
                    event=sim.get("event", "design_storm"),
                    result_json=sim,
                )
            )
            sc = plan["score_card"]
            session.merge(
                Score(
                    id=f"score-{pid}",
                    plan_id=pid,
                    total_score=float(sc["total_score"]),
                    submittable=bool(sc.get("submittable", True)),
                    score_card_json=sc,
                )
            )

            # Replace seeded spatial placements for this plan
            session.execute(text("DELETE FROM plan_placements WHERE plan_id = :pid"), {"pid": pid})
            minx, miny, maxx, maxy = shape(geom_by_ward[wid]).bounds
            for idx, pl in enumerate(plan["placements"]):
                tx = int(pl.get("tile_x", pl["x"]))
                ty = int(pl.get("tile_y", pl["y"]))
                intervention_id = pl.get("intervention_id", pl["type"])
                lon = minx + ((tx + 0.5) / 24.0) * (maxx - minx)
                lat = miny + ((ty + 0.5) / 16.0) * (maxy - miny)
                placement_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{pid}:{idx}:{tx}:{ty}"))
                session.execute(
                    text(
                        """
                        INSERT INTO plan_placements (
                            id, plan_id, ward_id, intervention_id, tile_x, tile_y, geom
                        )
                        VALUES (
                            :id, :plan_id, :ward_id, :intervention_id, :tile_x, :tile_y,
                            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
                        )
                        """
                    ),
                    {
                        "id": placement_uuid,
                        "plan_id": pid,
                        "ward_id": wid,
                        "intervention_id": intervention_id,
                        "tile_x": tx,
                        "tile_y": ty,
                        "lon": lon,
                        "lat": lat,
                    },
                )

        for comment in store.comments:
            session.merge(
                Comment(
                    id=comment["id"],
                    plan_id=comment["plan_id"],
                    author_name=comment["author_name"],
                    language=comment.get("language", "en"),
                    text=comment["text"],
                    theme=comment.get("theme", "general"),
                )
            )

        for review in store.council_recommendations:
            session.merge(
                CouncilReview(
                    id=review["id"],
                    plan_id=review["plan_id"],
                    submitted_by=review["submitted_by"],
                    stance=review["stance"],
                    climate_rationale=review["climate_rationale"],
                    municipal_response_status=review.get("municipal_response_status", "pending"),
                    municipal_response_text=review.get("municipal_response_text"),
                )
            )

        session.commit()


def run_seed() -> None:
    store.reset_and_seed()
    if STORAGE_MODE == "postgres":
        _seed_postgres()
    print(
        f"Seeded {len(store.wards)} synthetic wards, "
        f"{len(store.catalogue_map)} interventions, "
        f"{len(store.plans)} sample plans, and {len(store.users)} demo users "
        f"(mode={STORAGE_MODE})."
    )


if __name__ == "__main__":
    run_seed()
