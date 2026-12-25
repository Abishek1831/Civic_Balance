"""Idempotent seed script for PostgreSQL/SQLite tables and in-memory verification."""
from __future__ import annotations

from backend.app.config import STORAGE_MODE
from backend.app.database import managed_session
from backend.app.models import (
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


def _seed_relational_db(url: str | None = None) -> int:
    inserted = 0
    with managed_session(url) as db:
        role_descs = {
            "resident": "Ward resident designing and endorsing plans",
            "municipal": "Municipal officer approving funded portfolios",
            "analyst": "Policy and GIS fairness analyst",
            "youth_council": "Youth and Future Generations Council reviewer",
        }
        for rname, desc in role_descs.items():
            if db.get(Role, rname) is None:
                db.add(Role(name=rname, description=desc))
                inserted += 1

        for u in store.users.values():
            if db.get(User, u["id"]) is None:
                db.add(User(
                    id=u["id"],
                    name=u["name"],
                    email=u["email"],
                    role=u["role"],
                    password_hash=u["password_hash"],
                ))
                inserted += 1

        if db.get(Budget, "city-municipal-2026") is None:
            db.add(Budget(
                id="city-municipal-2026",
                ward_id=None,
                pool="municipal",
                amount_inr=store.city_budget_inr,
                round_label="2026-R1",
            ))
            inserted += 1
        if db.get(Budget, "city-csr-2026") is None:
            db.add(Budget(
                id="city-csr-2026",
                ward_id=None,
                pool="csr",
                amount_inr=store.city_csr_pool_inr,
                round_label="2026-R1",
            ))
            inserted += 1

        for cid, spec in store.catalogue_map.items():
            if db.get(CatalogueItem, cid) is None:
                db.add(CatalogueItem(
                    id=cid,
                    name=spec["name"],
                    name_ta=spec.get("name_ta"),
                    category=spec["category"],
                    cost_inr=int(spec["cost_inr"]),
                    build_time_days=int(spec["build_time_days"]),
                    effect_radius_m=float(spec["effect_radius_m"]),
                    capacity_value=float(spec["capacity_value"]),
                    placement_rules=spec.get("placement_rules", {}),
                ))
                inserted += 1

        for pid, p in store.plans.items():
            if db.get(Plan, pid) is None:
                db.add(Plan(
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
                ))
                db.add(Simulation(
                    id=f"sim-{pid}",
                    plan_id=pid,
                    plan_hash=p["simulation"]["plan_hash"],
                    event=p["simulation"].get("event", "design_storm"),
                    result_json=p["simulation"],
                ))
                db.add(Score(
                    id=f"scr-{pid}",
                    plan_id=pid,
                    total_score=float(p["score_card"]["total_score"]),
                    submittable=bool(p["score_card"]["submittable"]),
                    score_card_json=p["score_card"],
                ))
                inserted += 3

        for c in store.comments:
            if db.get(Comment, c["id"]) is None:
                db.add(Comment(
                    id=c["id"],
                    plan_id=c["plan_id"],
                    author_name=c["author_name"],
                    language=c.get("language", "en"),
                    text=c["text"],
                    theme=c.get("theme", "general"),
                ))
                inserted += 1

        for r in store.council_recommendations:
            if db.get(CouncilReview, r["id"]) is None:
                db.add(CouncilReview(
                    id=r["id"],
                    plan_id=r["plan_id"],
                    submitted_by=r["submitted_by"],
                    stance=r["stance"],
                    climate_rationale=r["climate_rationale"],
                    municipal_response_status=r["municipal_response_status"],
                    municipal_response_text=r.get("municipal_response_text"),
                ))
                inserted += 1

        for n in store.notifications:
            if db.get(Notification, n["id"]) is None:
                db.add(Notification(
                    id=n["id"],
                    plan_id=n.get("plan_id"),
                    message=n["message"],
                ))
                inserted += 1

        db.commit()
    return inserted


def run_seed(db_url: str | None = None) -> None:
    store.reset_and_seed()
    if db_url or STORAGE_MODE in ("postgres", "sqlite"):
        inserted = _seed_relational_db(db_url)
        print(f"Seeded relational DB ({inserted} new rows).")
    print(
        f"Seeded in-memory store: {len(store.wards)} synthetic wards, "
        f"{len(store.catalogue_map)} interventions, "
        f"{len(store.plans)} sample plans, and {len(store.users)} demo users."
    )


if __name__ == "__main__":
    run_seed()
