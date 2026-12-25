"""Idempotent database seed loader for CIVIC-BALANCE / WARDWISE.

Loads synthetic bootstrap datasets from config/ and data/ (Member 3 ownership).
Demo user accounts are only seeded when ALLOW_DEMO_SEED=true and environment != production.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.core.data_loader import (  # noqa: E402
    load_catalogue_config,
    load_parameters_config,
    load_rubric_config,
    load_sample_plans_dataset,
    load_ward_boundaries_geojson,
    load_wards_dataset,
)
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.integrations.registry import get_adapters  # noqa: E402
from app.models.auth import Role, User  # noqa: E402
from app.models.governance import (  # noqa: E402
    AllocatedProject,
    Budget,
    CouncilReview,
    DecisionLog,
    Milestone,
)
from app.models.participation import VotingRound  # noqa: E402
from app.models.planning import (  # noqa: E402
    InterventionCatalogue,
    Plan,
    PlanPlacement,
    PlanVersion,
    Score,
    Simulation,
    Ward,
)
from app.security.passwords import hash_password  # noqa: E402
from app.services.plan_utils import (  # noqa: E402
    compute_canonical_plan_hash,
    compute_server_cost_and_days,
    compute_simulation_cache_key,
    load_catalogue_map,
    plan_to_record_dict,
    ward_to_dict,
)

ROLES = [
    ("resident", "resident", "Ward resident participant who designs, submits, comments, and endorses plans"),
    ("municipal", "municipal", "Municipal officer authorized to approve/defer/reject plans and respond to council"),
    ("analyst", "analyst", "Policy and GIS analyst running portfolio optimization and fairness audits"),
    ("youth_council", "youth_council", "Youth & Future Generations Council member submitting climate reviews"),
]

DEMO_ACCOUNTS = [
    ("user-res-01", "Anitha K.", "resident@wardwise.local", "resident", "ward-01", "+919876543210"),
    ("user-res-02", "Suresh V.", "resident2@wardwise.local", "resident", "ward-04", "+919876543211"),
    ("user-mun-01", "Commissioner R. Selvam", "municipal@wardwise.local", "municipal", None, "+919876543220"),
    ("user-ana-01", "Priya M. (GIS & Policy)", "analyst@wardwise.local", "analyst", None, "+919876543230"),
    ("user-yfc-01", "Karthik S. (Youth Council)", "youth@wardwise.local", "youth_council", "ward-01", "+919876543240"),
]


def seed_database(
    db: Session, *, allow_demo_users: bool | None = None, demo_password: str | None = None
) -> dict[str, int]:
    settings = get_settings()
    if allow_demo_users is None:
        allow_demo_users = settings.allow_demo_seed and not settings.is_production
    if settings.is_production and allow_demo_users:
        raise RuntimeError("Refusing to seed demo users in production environment.")

    counts = {"roles": 0, "wards": 0, "catalogue": 0, "budgets": 0, "users": 0, "plans": 0}

    # 1. Roles
    for role_id, role_name, desc in ROLES:
        if db.scalar(select(Role.id).where(Role.id == role_id)) is None:
            db.add(Role(id=role_id, name=role_name, description=desc))
            counts["roles"] += 1
    db.flush()

    # 2. Wards & GeoJSON boundaries
    wards_data = load_wards_dataset()
    city_budget = wards_data.get("cityBudget", {})
    fiscal_year = str(city_budget.get("fiscalYear", "2026-27"))
    boundaries_by_ward: dict[str, dict] = {}
    try:
        gj = load_ward_boundaries_geojson()
        for feat in gj.get("features", []):
            wid = feat.get("properties", {}).get("wardId")
            if wid:
                boundaries_by_ward[wid] = feat.get("geometry")
    except FileNotFoundError:
        pass

    for w in wards_data.get("wards", []):
        wid = w["id"]
        baseline = {
            k: w[k]
            for k in (
                "baselineHouseholdsFlooded",
                "baselineWaterShortageDays",
                "baselineWasteCoveragePercent",
                "baselineCanopyPercent",
                "baselineRoadLitPercent",
            )
            if k in w
        }
        existing_ward = db.scalar(select(Ward).where(Ward.id == wid))
        if existing_ward is None:
            db.add(
                Ward(
                    id=wid,
                    code=w["code"],
                    name=w["name"],
                    primary_issue=w["primaryIssue"],
                    households=int(w["households"]),
                    population=int(w["population"]),
                    municipal_budget_inr=int(w["municipalBudgetInr"]),
                    csr_pool_inr=int(w["csrPoolInr"]),
                    need_index=float(w["needIndex"]),
                    center_lat=float(w.get("centerLat", 13.0827)),
                    center_lng=float(w.get("centerLng", 80.2707)),
                    boundary_geojson=boundaries_by_ward.get(wid),
                    baseline_metrics=baseline,
                    grid_version=settings.grid_version,
                    is_synthetic=True,
                )
            )
            counts["wards"] += 1

    db.flush()

    for w in wards_data.get("wards", []):
        wid = w["id"]
        # Ward budgets
        for pool_name, alloc in (("municipal", int(w["municipalBudgetInr"])), ("csr", int(w["csrPoolInr"]))):
            bid = f"bud-{wid}-{pool_name}"
            if db.scalar(select(Budget.id).where(Budget.id == bid)) is None:
                db.add(
                    Budget(
                        id=bid,
                        scope="ward",
                        ward_id=wid,
                        pool=pool_name,
                        fiscal_year=fiscal_year,
                        allocated_inr=alloc,
                        spent_inr=0,
                        is_synthetic=True,
                    )
                )
                counts["budgets"] += 1

    # Citywide municipal (Rs 50 lakh) and CSR pool
    for pool_name, alloc in (
        ("municipal", int(city_budget.get("municipalBudgetInr", 5000000))),
        ("csr", int(city_budget.get("csrPoolInr", 1250000))),
    ):
        bid = f"bud-city-{pool_name}"
        if db.scalar(select(Budget.id).where(Budget.id == bid)) is None:
            db.add(
                Budget(
                    id=bid,
                    scope="city",
                    ward_id=None,
                    pool=pool_name,
                    fiscal_year=fiscal_year,
                    allocated_inr=alloc,
                    spent_inr=0,
                    is_synthetic=True,
                )
            )
            counts["budgets"] += 1
    db.flush()

    # Optional PostGIS geometry backfill
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        has_pg = db.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'postgis'")).first()
        if has_pg:
            import json

            for wid, geom in boundaries_by_ward.items():
                if geom:
                    db.execute(
                        text(
                            "UPDATE wards SET geom = ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) "
                            "WHERE id = :wid AND geom IS NULL"
                        ),
                        {"gj": json.dumps(geom), "wid": wid},
                    )

    # 3. Intervention Catalogue
    cat_cfg = load_catalogue_config()
    cat_version = str(cat_cfg.get("version", "0.1.0-bootstrap"))
    for item in cat_cfg.get("interventions", []):
        if db.scalar(select(InterventionCatalogue.id).where(InterventionCatalogue.id == item["id"])) is None:
            db.add(
                InterventionCatalogue(
                    id=item["id"],
                    name=item["name"],
                    name_ta=item["name_ta"],
                    category=item["category"],
                    cost_inr=int(item["cost_inr"]),
                    build_time_days=int(item["build_time_days"]),
                    effect_radius_meters=int(item["effect_radius_meters"]),
                    capacity=int(item["capacity"]),
                    maintenance_load=str(item.get("maintenance_load", "medium")),
                    allowed_pools=list(item.get("allowed_pools", ["municipal", "csr"])),
                    dependencies=list(item.get("dependencies", [])),
                    placement_rules=dict(item.get("placement_rules", {})),
                    source_note=str(item.get("source_note", "")),
                    config_version=cat_version,
                    is_synthetic=True,
                )
            )
            counts["catalogue"] += 1
    db.flush()

    # 4. Demo users (strictly gated off in production)
    email_to_user: dict[str, User] = {}
    if allow_demo_users:
        pw = demo_password or os.environ.get("DEMO_USER_PASSWORD") or settings.demo_user_password
        if not pw:
            pw = "WardwiseDemo!2026"
        pw_hash = hash_password(pw)
        for uid, name, email, role_name, ward_id, phone in DEMO_ACCOUNTS:
            existing_user = db.scalar(select(User).where(User.email == email))
            if existing_user is None:
                existing_user = User(
                    id=uid,
                    name=name,
                    email=email,
                    password_hash=pw_hash,
                    role_id=role_name,
                    ward_id=ward_id,
                    phone_number=phone,
                    is_active=True,
                    is_synthetic=True,
                )
                db.add(existing_user)
                counts["users"] += 1
            email_to_user[email] = existing_user
        db.flush()
    else:
        for _, _, email, _, _, _ in DEMO_ACCOUNTS:
            u = db.scalar(select(User).where(User.email == email))
            if u:
                email_to_user[email] = u

    # 5. Active Voting Round
    rubric = load_rubric_config()
    voting_cfg = rubric.get("voting_rules", {})
    if db.scalar(select(VotingRound.id).where(VotingRound.id == "round-2026-q4")) is None:
        now = datetime.now(UTC)
        db.add(
            VotingRound(
                id="round-2026-q4",
                code="FY26-R1",
                name="2026 Participatory Climate Budgeting Round 1 (Synthetic)",
                status="active",
                credits_per_resident=int(voting_cfg.get("default_credits_per_resident", 100)),
                per_plan_vote_cap=int(voting_cfg.get("default_per_plan_vote_cap", 5)),
                starts_at=now - timedelta(days=7),
                ends_at=now + timedelta(days=90),
                is_synthetic=True,
            )
        )
    db.flush()

    # 6. Sample Plans + deterministic simulation & score
    if email_to_user:
        catalogue_map = load_catalogue_map(db)
        params = load_parameters_config()
        adapters = get_adapters()
        ev = dict(params["design_events"][settings.default_design_event_id])
        ev["id"] = settings.default_design_event_id
        sample_plans = load_sample_plans_dataset().get("plans", [])
        default_owner = next(iter(email_to_user.values()))

        for sp in sample_plans:
            pid = sp["id"]
            if db.scalar(select(Plan.id).where(Plan.id == pid)) is not None:
                continue
            ward = db.scalar(select(Ward).where(Ward.id == sp["wardId"]))
            if ward is None:
                continue
            owner = email_to_user.get(sp["authorEmail"], default_owner)
            placements = [
                {
                    "intervention_id": p["interventionId"],
                    "x": int(p["x"]),
                    "y": int(p["y"]),
                }
                for p in sp["placements"]
            ]
            grid = adapters.gis.build_ward_grid(ward.id, float(ward.center_lat), float(ward.center_lng), True)
            limit = int(ward.csr_pool_inr) if sp["budgetPool"] == "csr" else int(ward.municipal_budget_inr)
            val = adapters.gis.validate_plan(grid, catalogue_map, sp["budgetPool"], limit, placements)
            total_cost, est_days = compute_server_cost_and_days(placements, catalogue_map)
            plan_hash = compute_canonical_plan_hash(ward.id, sp["budgetPool"], placements)

            plan = Plan(
                id=pid,
                ward_id=ward.id,
                owner_id=owner.id,
                author_name=sp["authorName"],
                title=sp["title"],
                description=f"Synthetic demo plan for {ward.name}.",
                budget_pool=sp["budgetPool"],
                status=sp.get("status", "submitted"),
                visibility="public",
                total_cost_inr=total_cost,
                estimated_days=est_days,
                current_version=1,
                canonical_hash=plan_hash,
                support_votes=int(sp.get("supportVotes", 0)),
                is_valid=bool(val["valid"]),
                is_synthetic=True,
                submitted_at=datetime.now(UTC),
            )
            db.add(plan)
            db.flush()

            for p in placements:
                db.add(
                    PlanPlacement(
                        id=f"plc-{uuid.uuid4().hex[:16]}",
                        plan_id=plan.id,
                        ward_id=ward.id,
                        intervention_id=p["intervention_id"],
                        x=p["x"],
                        y=p["y"],
                    )
                )
            db.add(
                PlanVersion(
                    id=f"pver-{uuid.uuid4().hex[:16]}",
                    plan_id=plan.id,
                    version_number=1,
                    title=plan.title,
                    budget_pool=plan.budget_pool,
                    placements_snapshot=placements,
                    canonical_hash=plan_hash,
                    total_cost_inr=total_cost,
                    estimated_days=est_days,
                    is_submitted=True,
                    is_immutable=True,
                    created_by=owner.id,
                )
            )
            db.flush()

            cache_key = compute_simulation_cache_key(
                plan_hash=plan_hash,
                model_version=adapters.simulation.model_version,
                param_version=str(params.get("version", "0.1.0-bootstrap")),
                grid_version=str(grid.get("grid_version", ward.grid_version)),
                event_id=ev["id"],
                event_version=str(ev.get("version", "1.0")),
            )
            sim_row = db.scalar(select(Simulation).where(Simulation.cache_key == cache_key))
            if sim_row is None:
                sim_out = adapters.simulation.simulate(
                    grid, plan_to_record_dict(plan), ev, catalogue_map, params, ward_to_dict(ward)
                )
                sim_row = Simulation(
                    id=f"sim-{uuid.uuid4().hex[:14]}",
                    plan_id=plan.id,
                    plan_hash=plan_hash,
                    event_id=ev["id"],
                    cache_key=cache_key,
                    model_version=sim_out["model_version"],
                    param_version=sim_out["param_version"],
                    grid_version=sim_out["grid_version"],
                    event_version=sim_out["event_version"],
                    adapter_status=sim_out["adapter_status"],
                    status="completed",
                    is_simulated_estimate=True,
                    indicators=sim_out["indicators"],
                    water_depth_frames=sim_out["water_depth_frames"],
                )
                db.add(sim_row)
                db.flush()

            card = adapters.scoring.score(
                plan=plan_to_record_dict(plan),
                sim={"indicators": sim_row.indicators},
                ward=ward_to_dict(ward),
                validation=val,
                rubric=rubric,
                catalogue_by_id=catalogue_map,
                support_votes=int(plan.support_votes),
            )
            db.add(
                Score(
                    id=f"scr-{uuid.uuid4().hex[:14]}",
                    plan_id=plan.id,
                    simulation_id=sim_row.id,
                    plan_hash=plan_hash,
                    rubric_version=card["rubric_version"],
                    adapter_status=card["adapter_status"],
                    total_score=float(card["total_score"]),
                    gates_passed=bool(card["gates_passed"]),
                    gate_failures=list(card["gate_failures"]),
                    components=list(card["components"]),
                )
            )
            counts["plans"] += 1

        db.flush()

        # 7. Seed one historical decision log + approved project matching Member 1's fixture
        water_plan = db.scalar(select(Plan).where(Plan.id == "plan-w03-water"))
        officer = email_to_user.get("municipal@wardwise.local")
        youth = email_to_user.get("youth@wardwise.local")
        if water_plan and officer and db.scalar(select(DecisionLog.id).where(DecisionLog.id == "dec-seed-01")) is None:
            water_score = db.scalar(
                select(Score).where(Score.plan_id == water_plan.id).order_by(Score.created_at.desc())
            )
            water_sim = db.scalar(
                select(Simulation).where(Simulation.plan_id == water_plan.id).order_by(Simulation.created_at.desc())
            )
            water_plan.status = "approved"
            db.add(
                DecisionLog(
                    id="dec-seed-01",
                    actor_id=officer.id,
                    actor_name=officer.name,
                    actor_role="municipal",
                    action="approved",
                    entity_type="plan",
                    entity_id=water_plan.id,
                    plan_id=water_plan.id,
                    plan_title=water_plan.title,
                    ward_id=water_plan.ward_id,
                    previous_state="verified",
                    new_state="approved",
                    reason="Addresses dry-season water shortage in Ward 03 with strong equity reach (synthetic seed).",
                    plan_score=float(water_score.total_score) if water_score else 0.0,
                    request_id="seed-init",
                    metadata_json={"costInr": int(water_plan.total_cost_inr), "isSynthetic": True},
                )
            )
            city_mun = db.scalar(
                select(Budget).where(Budget.scope == "city", Budget.ward_id.is_(None), Budget.pool == "municipal")
            )
            ward_mun = db.scalar(
                select(Budget).where(
                    Budget.scope == "ward", Budget.ward_id == water_plan.ward_id, Budget.pool == "municipal"
                )
            )
            if city_mun and ward_mun:
                city_mun.spent_inr = int(water_plan.total_cost_inr)
                ward_mun.spent_inr = int(water_plan.total_cost_inr)
            prj = AllocatedProject(
                id="prj-seed-w03-water",
                plan_id=water_plan.id,
                ward_id=water_plan.ward_id,
                budget_pool="municipal",
                approved_budget_inr=int(water_plan.total_cost_inr),
                planned_expenditure_inr=int(water_plan.total_cost_inr),
                actual_expenditure_inr=0,
                status="approved",
                completion_percent=0,
                estimated_impact={
                    "label": "estimated",
                    "isSimulatedEstimate": True,
                    "indicators": dict(water_sim.indicators) if water_sim else {},
                },
                planned_impact={
                    "label": "planned",
                    "targetIndicators": dict(water_sim.indicators) if water_sim else {},
                },
                verified_impact=None,
            )
            db.add(prj)
            db.flush()
            db.add(
                Milestone(
                    id="mls-seed-01",
                    project_id=prj.id,
                    title="Site Survey & Public Land Clearance",
                    description="Verify municipal plot markers before tank excavation (synthetic seed).",
                    status="planned",
                    planned_spend_inr=35000,
                    actual_spend_inr=0,
                    completion_percent=0,
                )
            )

        # 8. Seed one pending Youth Council climate review
        drain_plan = db.scalar(select(Plan).where(Plan.id == "plan-w01-drainage"))
        if (
            drain_plan
            and youth
            and db.scalar(select(CouncilReview.id).where(CouncilReview.id == "crev-seed-01")) is None
        ):
            db.add(
                CouncilReview(
                    id="crev-seed-01",
                    plan_id=drain_plan.id,
                    reviewer_id=youth.id,
                    reviewer_name=youth.name,
                    climate_lens="10-year extreme monsoon resilience",
                    recommendation="Prioritize bio-swale maintenance schedule and native permeable lining before monsoon onset.",
                    suggested_stance="support_with_conditions",
                    status="pending",
                    due_at=datetime.now(UTC) + timedelta(days=14),
                )
            )

    db.commit()
    return counts


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        summary = seed_database(db)
        print("Seed completed (idempotent):", summary)
    finally:
        db.close()


if __name__ == "__main__":
    main()
