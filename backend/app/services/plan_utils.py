from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning import InterventionCatalogue, Plan, Ward


def compute_canonical_plan_hash(
    ward_id: str,
    budget_pool: str,
    placements: list[dict[str, Any]],
) -> str:
    """Deterministic SHA-256 hash independent of placement submission order."""
    normalized = sorted(
        (
            {
                "intervention_id": str(p["intervention_id"]),
                "x": int(p["x"]),
                "y": int(p["y"]),
            }
            for p in placements
        ),
        key=lambda item: (item["x"], item["y"], item["intervention_id"]),
    )
    payload = {
        "ward_id": ward_id,
        "budget_pool": budget_pool,
        "placements": normalized,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_simulation_cache_key(
    plan_hash: str,
    model_version: str,
    param_version: str,
    grid_version: str,
    event_id: str,
    event_version: str,
) -> str:
    raw = "|".join([plan_hash, model_version, param_version, grid_version, event_id, event_version])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def catalogue_item_to_dict(item: InterventionCatalogue) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "name_ta": item.name_ta,
        "category": item.category,
        "cost_inr": int(item.cost_inr),
        "build_time_days": int(item.build_time_days),
        "effect_radius_meters": int(item.effect_radius_meters),
        "capacity": int(item.capacity),
        "maintenance_load": item.maintenance_load,
        "allowed_pools": list(item.allowed_pools or ["municipal", "csr"]),
        "dependencies": list(item.dependencies or []),
        "source_note": item.source_note,
        "is_synthetic": bool(item.is_synthetic),
        "placement_rules": {
            "public_land_only": bool(item.placement_rules.get("public_land_only", True)),
            "max_slope_percent": float(item.placement_rules.get("max_slope_percent", 12)),
            "min_distance_meters": int(item.placement_rules.get("min_distance_meters", 10)),
            "disallow_on_buildings_or_roads": bool(item.placement_rules.get("disallow_on_buildings_or_roads", True)),
        },
    }


def load_catalogue_map(db: Session) -> dict[str, dict[str, Any]]:
    items = db.scalars(select(InterventionCatalogue)).all()
    return {item.id: catalogue_item_to_dict(item) for item in items}


def ward_to_dict(ward: Ward) -> dict[str, Any]:
    return {
        "id": ward.id,
        "code": ward.code,
        "name": ward.name,
        "primary_issue": ward.primary_issue,
        "households": int(ward.households),
        "population": int(ward.population),
        "municipal_budget_inr": int(ward.municipal_budget_inr),
        "csr_pool_inr": int(ward.csr_pool_inr),
        "need_index": float(ward.need_index),
        "center_lat": float(ward.center_lat),
        "center_lng": float(ward.center_lng),
        "grid_version": ward.grid_version,
        "is_synthetic": bool(ward.is_synthetic),
        **(ward.baseline_metrics or {}),
    }


def compute_server_cost_and_days(
    placements: list[dict[str, Any]],
    catalogue_by_id: dict[str, dict[str, Any]],
) -> tuple[int, int]:
    total_cost = 0
    max_days = 0
    for p in placements:
        item = catalogue_by_id.get(p["intervention_id"])
        if item:
            total_cost += int(item["cost_inr"])
            max_days = max(max_days, int(item["build_time_days"]))
    return total_cost, max_days


def plan_to_record_dict(plan: Plan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "ward_id": plan.ward_id,
        "owner_id": plan.owner_id,
        "author_name": plan.author_name,
        "title": plan.title,
        "description": plan.description,
        "budget_pool": plan.budget_pool,
        "visibility": plan.visibility,
        "placements": [
            {"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)}
            for p in sorted(plan.placements, key=lambda item: (item.y, item.x, item.intervention_id))
        ],
        "status": plan.status,
        "total_cost_inr": int(plan.total_cost_inr),
        "estimated_days": int(plan.estimated_days),
        "current_version": int(plan.current_version),
        "canonical_hash": plan.canonical_hash,
        "forked_from_plan_id": plan.forked_from_plan_id,
        "support_votes": int(plan.support_votes),
        "is_valid": bool(plan.is_valid),
        "is_synthetic": bool(plan.is_synthetic),
        "submitted_at": plan.submitted_at,
        "updated_at": plan.updated_at,
    }
