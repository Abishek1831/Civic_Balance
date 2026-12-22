from __future__ import annotations

from typing import Any, Dict, List

from ortools.sat.python import cp_model

from backend.app.gis.fairness import compute_fairness_audit


def _solve_scenario(
    scenario_key: str,
    wards: List[Dict[str, Any]],
    candidate_plans: List[Dict[str, Any]],
    budget_inr: int,
    min_high_need_wards: int,
) -> Dict[str, Any]:
    model = cp_model.CpModel()
    x = {p["id"]: model.NewBoolVar(f"x_{p['id']}") for p in candidate_plans}

    # Constraint 1: Total cost <= city budget (integer rupees)
    model.Add(sum(int(p["total_cost_inr"]) * x[p["id"]] for p in candidate_plans) <= int(budget_inr))

    # Constraint 2: At most one plan per ward
    by_ward: Dict[str, List[Dict[str, Any]]] = {}
    for p in candidate_plans:
        by_ward.setdefault(p["ward_id"], []).append(p)
    for wid, plist in by_ward.items():
        model.Add(sum(x[p["id"]] for p in plist) <= 1)

    high_need_ids = {w["id"] for w in wards if w.get("is_high_need")}
    ward_need_map = {w["id"]: float(w["need_index"]) for w in wards}

    # Constraint 3: Minimum coverage floor for documented high-need wards (Balanced scenario enforces floor)
    if scenario_key == "C_balanced" and min_high_need_wards > 0:
        high_need_vars = [x[p["id"]] for p in candidate_plans if p["ward_id"] in high_need_ids]
        model.Add(sum(high_need_vars) >= min_high_need_wards)

    # Objectives (scaled to integers for CP-SAT)
    obj_terms = []
    for p in candidate_plans:
        wid = p["ward_id"]
        need = ward_need_map.get(wid, 0.5)
        comps = p.get("score_card", {}).get("components", {})
        impact = float(comps.get("impact", 50.0))
        env = float(comps.get("environment", 50.0))
        total_score = float(p.get("score_card", {}).get("total_score", 50.0))
        votes = int(p.get("support_votes", 0))

        if scenario_key == "A_popularity":
            coeff = int(round(votes * 100))
        elif scenario_key == "B_need":
            coeff = int(round(need * impact * 100))
        else:  # C_balanced WARDWISE
            fairness_bonus = 22.0 if wid in high_need_ids else 0.0
            coeff = int(round((total_score * 0.55 + need * impact * 0.25 + env * 0.20 + fairness_bonus) * 100))
        obj_terms.append(coeff * x[p["id"]])

    model.Maximize(sum(obj_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Honest infeasibility diagnosis
        min_hn_costs = sorted(
            min(int(p["total_cost_inr"]) for p in by_ward[wid])
            for wid in high_need_ids
            if wid in by_ward
        )
        needed_for_floor = sum(min_hn_costs[:min_high_need_wards]) if min_high_need_wards <= len(min_hn_costs) else -1
        return {
            "scenario": scenario_key,
            "status": "infeasible",
            "selected_plan_ids": [],
            "selected_plans": [],
            "total_cost_inr": 0,
            "budget_inr": int(budget_inr),
            "budget_utilization_pct": 0.0,
            "total_score_sum": 0.0,
            "high_need_wards_funded": 0,
            "infeasibility_report": {
                "conflicting_constraint": (
                    f"min_high_need_wards ({min_high_need_wards}) cannot be satisfied within budget Rs {budget_inr:,}."
                ),
                "minimum_budget_estimate_inr": needed_for_floor if needed_for_floor > 0 else None,
                "suggestions": [
                    f"Increase budget to at least Rs {needed_for_floor:,}." if needed_for_floor > 0 else "Reduce min_high_need_wards.",
                    "Lower the minimum high-need ward coverage floor.",
                    "Allow lower-cost phased plans inside high-need wards.",
                ],
            },
            "fairness": compute_fairness_audit(wards, [], scenario_key),
        }

    selected = [p for p in candidate_plans if solver.Value(x[p["id"]]) == 1]
    total_cost = sum(int(p["total_cost_inr"]) for p in selected)
    hn_funded = sum(1 for p in selected if p["ward_id"] in high_need_ids)
    fairness = compute_fairness_audit(wards, selected, scenario_key)

    return {
        "scenario": scenario_key,
        "status": "optimal" if status == cp_model.OPTIMAL else "feasible",
        "selected_plan_ids": [p["id"] for p in selected],
        "selected_plans": [
            {
                "id": p["id"],
                "ward_id": p["ward_id"],
                "title": p["title"],
                "total_cost_inr": int(p["total_cost_inr"]),
                "total_score": p.get("score_card", {}).get("total_score", 0.0),
                "support_votes": int(p.get("support_votes", 0)),
            }
            for p in selected
        ],
        "total_cost_inr": total_cost,
        "budget_inr": int(budget_inr),
        "budget_utilization_pct": round((total_cost / max(1, budget_inr)) * 100.0, 1),
        "total_score_sum": round(sum(float(p.get("score_card", {}).get("total_score", 0.0)) for p in selected), 1),
        "total_support_votes": sum(int(p.get("support_votes", 0)) for p in selected),
        "high_need_wards_funded": hn_funded,
        "infeasibility_report": None,
        "fairness": fairness,
    }


def optimize_scenarios(
    wards: List[Dict[str, Any]],
    candidate_plans: List[Dict[str, Any]],
    budget_inr: int = 5000000,
    min_high_need_wards: int = 2,
) -> Dict[str, Any]:
    """Compare Scenarios A (Popularity), B (Need), and C (Balanced WARDWISE) using Google OR-Tools CP-SAT."""
    scen_a = _solve_scenario("A_popularity", wards, candidate_plans, budget_inr, 0)
    scen_b = _solve_scenario("B_need", wards, candidate_plans, budget_inr, 0)
    scen_c = _solve_scenario("C_balanced", wards, candidate_plans, budget_inr, min_high_need_wards)

    return {
        "solver": "Google OR-Tools CP-SAT",
        "budget_inr": int(budget_inr),
        "min_high_need_wards": int(min_high_need_wards),
        "scenarios": {
            "A_popularity": scen_a,
            "B_need": scen_b,
            "C_balanced": scen_c,
        },
        "explanation": (
            "Scenario A maximizes raw community votes and can favor louder low-need wards. "
            "Scenario B maximizes need-weighted impact but may concentrate spending. "
            "Scenario C (WARDWISE) balances Plan Score, need, environment, and a high-need ward coverage floor."
        ),
    }
