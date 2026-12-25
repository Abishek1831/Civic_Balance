"""Idempotent seed script for PostgreSQL/PostGIS, SQLite, and in-memory verification."""
from __future__ import annotations

import json
import uuid
from typing import Dict

from shapely.geometry import shape
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app.config import DATABASE_URL, ROOT_DIR, STORAGE_MODE
from backend.app.database import managed_session
from backend.app.gis.grid_builder import load_wards_geojson
from backend.app.models import (
    Base,
    Budget,
    CatalogueItem,
    Comment,
    CouncilReview,
    Notification,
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


def _seed_relational_db(url: str | None = None) -> int:
    """Idempotently seed all relational ORM tables (works with SQLite or Postgres without PostGIS DDL)."""
    inserted = 0
    with managed_session(url) as db:
        for rname, desc in ROLE_DESCRIPTIONS.items():
            if db.get(Role, rname) is None:
                db.add(Role(name=rname, description=desc))
                inserted += 1

        for u in store.users.values():
            if db.get(User, u["id"]) is None:
                db.add(
                    User(
                        id=u["id"],
                        name=u["name"],
                        email=u["email"],
                        role=u["role"],
                        password_hash=u["password_hash"],
                    )
                )
                inserted += 1

        if db.get(Budget, "city-municipal-2026") is None:
            db.add(
                Budget(
                    id="city-municipal-2026",
                    ward_id=None,
                    pool="municipal",
                    amount_inr=store.city_budget_inr,
                    round_label="2026-R1",
                )
            )
            inserted += 1
        if db.get(Budget, "city-csr-2026") is None:
            db.add(
                Budget(
                    id="city-csr-2026",
                    ward_id=None,
                    pool="csr",
                    amount_inr=store.city_csr_pool_inr,
                    round_label="2026-R1",
                )
            )
            inserted += 1

        for cid, spec in store.catalogue_map.items():
            if db.get(CatalogueItem, cid) is None:
                db.add(
                    CatalogueItem(
                        id=cid,
                        name=spec["name"],
                        name_ta=spec.get("name_ta"),
                        category=spec["category"],
                        cost_inr=int(spec["cost_inr"]),
                        build_time_days=int(spec["build_time_days"]),
                        effect_radius_m=float(spec["effect_radius_m"]),
                        capacity_value=float(spec["capacity_value"]),
                        placement_rules=spec.get("placement_rules", {}),
                    )
                )
                inserted += 1

        for pid, p in store.plans.items():
            if db.get(Plan, pid) is None:
                db.add(
                    Plan(
                        id=pid,
                        ward_id=p["ward_id"],
                        title=p["title"],
                        description=p.get("description", ""),
                        author_id=p.get("author_id"),
                        budget_pool=p.get("budget_pool", "municipal"),
                        status=p.get("status", "draft"),
                        version=int(p.get("version", 1)),
                        total_cost_inr=int(p.get("total_cost_inr", 0)),
                        support_votes=int(p.get("support_votes", 0)),
                    )
                )
                db.add(
                    Simulation(
                        id=f"sim-{pid}",
                        plan_id=pid,
                        plan_hash=p["simulation"]["plan_hash"],
                        event=p["simulation"].get("event", "design_storm"),
                        result_json=p["simulation"],
                    )
                )
                db.add(
                    Score(
                        id=f"scr-{pid}",
                        plan_id=pid,
                        total_score=float(p["score_card"]["total_score"]),
                        submittable=bool(p["score_card"]["submittable"]),
                        score_card_json=p["score_card"],
                    )
                )
                inserted += 3

        for c in store.comments:
            if db.get(Comment, c["id"]) is None:
                db.add(
                    Comment(
                        id=c["id"],
                        plan_id=c["plan_id"],
                        author_name=c["author_name"],
                        language=c.get("language", "en"),
                        text=c["text"],
                        theme=c.get("theme", "general"),
                    )
                )
                inserted += 1

        for r in store.council_recommendations:
            if db.get(CouncilReview, r["id"]) is None:
                db.add(
                    CouncilReview(
                        id=r["id"],
                        plan_id=r["plan_id"],
                        submitted_by=r["submitted_by"],
                        stance=r["stance"],
                        climate_rationale=r["climate_rationale"],
                        municipal_response_status=r["municipal_response_status"],
                        municipal_response_text=r.get("municipal_response_text"),
                    )
                )
                inserted += 1

        for n in store.notifications:
            if db.get(Notification, n["id"]) is None:
                db.add(
                    Notification(
                        id=n["id"],
                        plan_id=n.get("plan_id"),
                        message=n["message"],
                    )
                )
                inserted += 1

        db.commit()
    return inserted


def _seed_postgres() -> None:
    """Create schema if needed and idempotently seed all PostgreSQL & PostGIS tables."""
    engine = create_engine(_sqlalchemy_url(DATABASE_URL), future=True)
    try:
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
    finally:
        engine.dispose()


def run_seed(db_url: str | None = None) -> None:
    store.reset_and_seed()
    if db_url:
        inserted = _seed_relational_db(db_url)
        print(f"Seeded relational DB ({inserted} new rows).")
    elif STORAGE_MODE == "postgres":
        _seed_postgres()
    elif STORAGE_MODE == "sqlite":
        inserted = _seed_relational_db()
        print(f"Seeded SQLite DB ({inserted} new rows).")
    print(
        f"Seeded in-memory store: {len(store.wards)} wards, "
        f"{len(store.catalogue_map)} interventions, "
        f"{len(store.plans)} sample plans, and {len(store.users)} demo users "
        f"(mode={STORAGE_MODE})."
    )


if __name__ == "__main__":
    run_seed()
