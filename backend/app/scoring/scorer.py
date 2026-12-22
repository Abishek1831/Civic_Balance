from __future__ import annotations

from typing import Any, Dict, List

from backend.app.gis.validity import validate_plan_placements


def compute_plan_cost(placements: List[Dict[str, Any]], catalogue_map: Dict[str, Dict[str, Any]]) -> Dict[str, int]:
    total_cost = 0
    total_maint = 0
    total_build_days = 0
    for p in placements:
        spec = catalogue_map.get(p.get("type", ""), {})
        total_cost += int(spec.get("cost_inr", 0))
        total_maint += int(spec.get("maintenance_annual_inr", 0))
        total_build_days += int(spec.get("build_time_days", 0))
    return {
        "total_cost_inr": total_cost,
        "annual_maintenance_inr": total_maint,
        "total_builder_days": total_build_days,
    }


def score_from_components(components: Dict[str, float], rubric: Dict[str, Any]) -> float:
    """Weighted sum formula matching Blueprint Section 5 (normalized 0..100, weights sum to 1.0)."""
    weights = rubric["weights"]
    total = 0.0
    for key, cfg in weights.items():
        val = max(0.0, min(100.0, float(components.get(key, 0.0))))
        total += float(cfg["weight"]) * val
    return round(total, 1)


def score_plan(
    grid: Dict[str, Any],
    placements: List[Dict[str, Any]],
    sim: Dict[str, Any],
    catalogue_map: Dict[str, Dict[str, Any]],
    rubric: Dict[str, Any],
    support_votes: int = 0,
    budget_pool: str = "municipal",
    max_support_votes: int = 100,
) -> Dict[str, Any]:
    """Compute transparent 0..100 Plan Score with hard gates and plain-language explanations."""
    costs = compute_plan_cost(placements, catalogue_map)
    total_cost = costs["total_cost_inr"]
    budget_limit = int(grid["ward_budget_inr"] if budget_pool == "municipal" else grid["csr_pool_inr"])

    # Hard gates
    validation = validate_plan_placements(grid, placements, catalogue_map)
    pool_errors: List[str] = []
    for p in placements:
        spec = catalogue_map.get(p.get("type", ""), {})
        eligible = spec.get("eligible_pools", ["municipal"])
        if budget_pool not in eligible:
            pool_errors.append(f"{spec.get('name', p.get('type'))} is not eligible for '{budget_pool}' pool.")

    budget_ok = total_cost <= budget_limit and not pool_errors
    placement_ok = len(validation["errors"]) == 0
    deps_ok = len(validation["missing_dependencies"]) == 0

    gates = [
        {
            "id": "budget_limit",
            "passed": budget_ok,
            "reason": (
                f"Cost Rs {total_cost:,} is within Rs {budget_limit:,} {budget_pool} budget."
                if budget_ok
                else f"Budget gate failed: cost Rs {total_cost:,} vs limit Rs {budget_limit:,}. " + " ".join(pool_errors)
            ).strip(),
        },
        {
            "id": "legal_placement",
            "passed": placement_ok,
            "reason": "All placements satisfy land, slope, and distance rules." if placement_ok else "; ".join(validation["errors"][:3]),
        },
        {
            "id": "dependencies_met",
            "passed": deps_ok,
            "reason": "All required dependencies are included." if deps_ok else "; ".join(validation["missing_dependencies"]),
        },
    ]

    # Component scores (0..100)
    b = sim["baseline"]
    a = sim["after"]

    flood_red = max(0.0, (b["flooded_households"] - a["flooded_households"]) / max(1, b["flooded_households"]))
    water_red = max(0.0, (b["water_shortage_days"] - a["water_shortage_days"]) / max(1, b["water_shortage_days"]))
    waste_gain = max(0.0, (a["waste_coverage_pct"] - b["waste_coverage_pct"]) / 40.0)
    canopy_gain = max(0.0, (a["canopy_pct"] - b["canopy_pct"]) / 20.0)
    light_gain = max(0.0, (a["lighting_pct"] - b["lighting_pct"]) / 40.0)
    access_gain = max(0.0, (a["access_pct"] - b["access_pct"]) / 35.0)

    need_weight = 0.6 + 0.6 * float(grid["need_index"])
    raw_impact = (flood_red * 38.0 + water_red * 28.0 + waste_gain * 14.0 + canopy_gain * 10.0 + light_gain * 6.0 + access_gain * 4.0) * need_weight
    if total_cost > 0:
        efficiency_boost = min(15.0, (raw_impact / (total_cost / 100000.0)) * 2.2)
    else:
        efficiency_boost = 0.0
    impact = min(100.0, raw_impact + efficiency_boost) if placements else 0.0

    # Feasibility (soft factors)
    headroom = max(0.0, min(1.0, (budget_limit - total_cost) / max(1, budget_limit)))
    max_builders = int(rubric["builder_capacity"]["max_concurrent_builders"])
    target_days = float(rubric["builder_capacity"]["target_completion_days"])
    est_days = costs["total_builder_days"] / max(1, max_builders)
    time_score = max(0.0, min(1.0, 1.0 - max(0.0, est_days - target_days * 0.4) / target_days))
    maint_ratio = costs["annual_maintenance_inr"] / max(1, budget_limit)
    maint_score = max(0.0, min(1.0, 1.0 - maint_ratio * 4.0))
    dep_score = 1.0 if deps_ok else 0.2
    fcfg = rubric["feasibility_subfactors"]
    feasibility = 100.0 * (
        headroom * fcfg["budget_headroom"]
        + time_score * fcfg["build_time_vs_capacity"]
        + maint_score * fcfg["maintenance_burden"]
        + dep_score * fcfg["dependency_readiness"]
    )
    if not placements:
        feasibility = 0.0

    equity = min(100.0, float(a.get("equity_reach_pct", 0.0)) * (0.7 + 0.3 * float(grid["need_index"])))
    environment = min(
        100.0,
        (a.get("water_conserved_liters", 0.0) / 100000.0) * 35.0
        + max(0.0, a["canopy_pct"] - b["canopy_pct"]) * 5.0
        + a.get("waste_diverted_tonnes_yr", 0.0) * 0.5
        + flood_red * 30.0,
    )
    support = min(100.0, (max(0, support_votes) / max(1, max_support_votes)) * 100.0)

    components = {
        "impact": round(impact, 1),
        "feasibility": round(feasibility, 1),
        "equity": round(equity, 1),
        "environment": round(environment, 1),
        "support": round(support, 1),
    }
    total_score = score_from_components(components, rubric)
    all_gates_passed = all(g["passed"] for g in gates)

    explanations = [
        f"Impact ({components['impact']}/100, wt 35%): Flooded households {b['flooded_households']}→{a['flooded_households']}; water shortage days {b['water_shortage_days']}→{a['water_shortage_days']}.",
        f"Feasibility ({components['feasibility']}/100, wt 25%): Cost Rs {total_cost:,} / Rs {budget_limit:,}, est. {est_days:.0f} days with {max_builders} builders.",
        f"Equity ({components['equity']}/100, wt 20%): Estimated {a.get('equity_reach_pct', 0)}% reach into underserved tiles (infrastructure access only).",
        f"Environment ({components['environment']}/100, wt 10%): Canopy +{a['canopy_pct'] - b['canopy_pct']:.1f}%, water conserved {a.get('water_conserved_liters', 0):,.0f} L.",
        f"Community Support ({components['support']}/100, wt 10% CAPPED): {support_votes} endorsements — cannot override urgent documented need.",
    ]

    return {
        "total_score": total_score,
        "submittable": all_gates_passed and len(placements) > 0,
        "components": components,
        "weights": {k: v["weight"] for k, v in rubric["weights"].items()},
        "cost_inr": total_cost,
        "budget_limit_inr": budget_limit,
        "estimated_days": round(est_days, 1),
        "annual_maintenance_inr": costs["annual_maintenance_inr"],
        "hard_gates": gates,
        "explanations": explanations,
        "label": "simulated_estimate",
    }
