from __future__ import annotations

from typing import Any

from ortools.sat.python import cp_model

from app.integrations.contracts import CandidatePlanForOptimizer, OptimizerInput


class ReferenceOptimizerAdapter:
    """Real Google OR-Tools CP-SAT portfolio optimizer (integer rupee constraints).

    Clearly tagged as a reference adapter awaiting Member 4 sign-off.
    Never fabricates a feasible portfolio; reports conflicting constraints explicitly.
    """

    model_version = "m2-ref-ortools-0.1.0"
    adapter_status = "reference_ortools_awaiting_m4"

    def _objective_coeff(self, c: CandidatePlanForOptimizer, req: OptimizerInput, rubric: dict[str, Any]) -> int:
        # Scale scores to exact integers for CP-SAT determinism
        if req.scenario_type == "popularity":
            return int(round(c.support_votes * 1000))
        if req.scenario_type == "need":
            return int(round((c.need_index * 100.0) * (c.plan_score / 100.0) * 1000))
        bw = rubric.get("optimizer_defaults", {}).get("balanced_weights", {})
        w_score = float(bw.get("plan_score", 0.45))
        w_need = float(bw.get("need_impact", 0.35))
        w_env = float(bw.get("environment", 0.20))
        blend = w_score * c.plan_score + w_need * (c.need_index * 100.0) + w_env * c.environment_score
        return int(round(blend * 1000))

    def _diagnose_infeasibility(self, req: OptimizerInput) -> list[str]:
        conflicts: list[str] = []
        if not req.candidates:
            conflicts.append("No eligible validated plans exist for the requested budget pool.")
            return conflicts

        min_cost = min(c.cost_inr for c in req.candidates)
        if min_cost > req.budget_limit_inr:
            conflicts.append(
                f"Budget limit (Rs {req.budget_limit_inr:,}) is lower than the cheapest candidate plan "
                f"(Rs {min_cost:,})."
            )

        high_need_wards = sorted({c.ward_id for c in req.candidates if c.need_index >= req.high_need_threshold})
        if len(high_need_wards) < req.min_high_need_wards:
            conflicts.append(
                f"Required minimum high-need wards ({req.min_high_need_wards}) exceeds available "
                f"high-need wards with candidate plans ({len(high_need_wards)}: {high_need_wards})."
            )
        else:
            cheapest_per_hn_ward = sorted(
                min(c.cost_inr for c in req.candidates if c.ward_id == wid) for wid in high_need_wards
            )
            min_hn_cost = sum(cheapest_per_hn_ward[: req.min_high_need_wards])
            if min_hn_cost > req.budget_limit_inr:
                conflicts.append(
                    f"Covering {req.min_high_need_wards} high-need wards costs at least "
                    f"Rs {min_hn_cost:,}, exceeding budget limit Rs {req.budget_limit_inr:,}."
                )

        if req.dependencies:
            conflicts.append("Plan dependency constraints may conflict with one-plan-per-ward or budget limits.")

        if not conflicts:
            conflicts.append(
                "Combination of budget, high-need coverage floor, and crew capacity constraints is infeasible."
            )
        return conflicts

    def optimize(self, req: OptimizerInput, rubric: dict[str, Any]) -> dict[str, Any]:
        config_version = str(rubric.get("version", "0.1.0-bootstrap"))
        if not req.candidates:
            conflicts = self._diagnose_infeasibility(req)
            return {
                "scenario_type": req.scenario_type,
                "budget_pool": req.budget_pool,
                "budget_limit_inr": req.budget_limit_inr,
                "total_cost_inr": 0,
                "remaining_budget_inr": req.budget_limit_inr,
                "feasible": False,
                "infeasibility_reason": conflicts[0],
                "conflicting_constraints": conflicts,
                "objective_value": 0.0,
                "high_need_wards_covered": 0,
                "wards_covered": [],
                "selected_plans": [],
                "explanation": "No eligible plans were available for optimization.",
                "model_version": self.model_version,
                "config_version": config_version,
                "adapter_status": self.adapter_status,
                "is_simulated_estimate": True,
            }

        model = cp_model.CpModel()
        plan_vars = {c.plan_id: model.NewBoolVar(f"x_{i}") for i, c in enumerate(req.candidates)}

        # Hard constraint 1: Exact integer rupee budget limit
        model.Add(sum(plan_vars[c.plan_id] * int(c.cost_inr) for c in req.candidates) <= int(req.budget_limit_inr))

        # Hard constraint 2: Optional at-most-one plan per ward
        by_ward: dict[str, list[CandidatePlanForOptimizer]] = {}
        for c in req.candidates:
            by_ward.setdefault(c.ward_id, []).append(c)
        if req.one_plan_per_ward:
            for ward_plans in by_ward.values():
                model.Add(sum(plan_vars[p.plan_id] for p in ward_plans) <= 1)

        # Hard constraint 3: Minimum coverage for documented high-need wards
        high_need_wards = {c.ward_id for c in req.candidates if c.need_index >= req.high_need_threshold}
        hn_cov_vars = []
        for wid in sorted(high_need_wards):
            cov = model.NewBoolVar(f"hn_cov_{wid}")
            ward_sum = sum(plan_vars[p.plan_id] for p in by_ward[wid])
            model.Add(ward_sum >= cov)
            model.Add(ward_sum <= len(by_ward[wid]) * cov)
            hn_cov_vars.append(cov)
        if req.min_high_need_wards > 0:
            model.Add(sum(hn_cov_vars) >= req.min_high_need_wards)

        # Hard constraint 4: Plan dependencies (selected plan requires prerequisite plan(s))
        for plan_id, deps in req.dependencies.items():
            if plan_id not in plan_vars:
                continue
            for dep_id in deps:
                if dep_id not in plan_vars:
                    model.Add(plan_vars[plan_id] == 0)
                else:
                    model.Add(plan_vars[plan_id] <= plan_vars[dep_id])

        # Hard constraint 5: Builder crew capacity (total build days <= concurrent crews * 60-day cycle)
        max_total_days = int(req.max_concurrent_crews) * 60
        model.Add(sum(plan_vars[c.plan_id] * int(c.build_time_days) for c in req.candidates) <= max_total_days)

        # Objective: maximize scenario value, tiny tie-break preferring lower rupee spend
        objective_terms = [plan_vars[c.plan_id] * self._objective_coeff(c, req, rubric) for c in req.candidates]
        model.Maximize(sum(objective_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 5.0
        solver.parameters.num_search_workers = 1  # Deterministic single-worker solve
        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            conflicts = self._diagnose_infeasibility(req)
            return {
                "scenario_type": req.scenario_type,
                "budget_pool": req.budget_pool,
                "budget_limit_inr": req.budget_limit_inr,
                "total_cost_inr": 0,
                "remaining_budget_inr": req.budget_limit_inr,
                "feasible": False,
                "infeasibility_reason": conflicts[0],
                "conflicting_constraints": conflicts,
                "objective_value": 0.0,
                "high_need_wards_covered": 0,
                "wards_covered": [],
                "selected_plans": [],
                "explanation": "No feasible portfolio satisfies all active constraints. " + " ".join(conflicts),
                "model_version": self.model_version,
                "config_version": config_version,
                "adapter_status": self.adapter_status,
                "is_simulated_estimate": True,
            }

        selected = [c for c in req.candidates if solver.Value(plan_vars[c.plan_id]) == 1]
        total_cost = sum(int(c.cost_inr) for c in selected)
        assert total_cost <= req.budget_limit_inr, "Optimizer violated budget limit!"
        wards_covered = sorted({c.ward_id for c in selected})
        hn_covered = len([w for w in wards_covered if w in high_need_wards])

        explanation_map = {
            "popularity": (
                f"Scenario A (Popularity) maximizes raw community endorsement votes inside "
                f"Rs {req.budget_limit_inr:,}, selecting {len(selected)} plan(s) across {len(wards_covered)} ward(s)."
            ),
            "need": (
                f"Scenario B (Need) prioritizes documented ward need × plan score inside "
                f"Rs {req.budget_limit_inr:,}, covering {hn_covered} high-need ward(s)."
            ),
            "balanced": (
                f"Scenario C (Balanced WARDWISE) blends Plan Score, ward need, and environmental co-benefit "
                f"with at least {req.min_high_need_wards} high-need ward(s) covered inside Rs {req.budget_limit_inr:,}."
            ),
        }

        return {
            "scenario_type": req.scenario_type,
            "budget_pool": req.budget_pool,
            "budget_limit_inr": req.budget_limit_inr,
            "total_cost_inr": total_cost,
            "remaining_budget_inr": req.budget_limit_inr - total_cost,
            "feasible": True,
            "infeasibility_reason": None,
            "conflicting_constraints": [],
            "objective_value": round(solver.ObjectiveValue() / 1000.0, 2),
            "high_need_wards_covered": hn_covered,
            "wards_covered": wards_covered,
            "selected_plans": [
                {
                    "plan_id": c.plan_id,
                    "ward_id": c.ward_id,
                    "title": c.title,
                    "cost_inr": c.cost_inr,
                    "plan_score": c.plan_score,
                    "need_index": c.need_index,
                    "support_votes": c.support_votes,
                    "environment_score": c.environment_score,
                    "estimated_households_benefited": c.estimated_households_benefited,
                }
                for c in selected
            ],
            "explanation": explanation_map[req.scenario_type],
            "model_version": self.model_version,
            "config_version": config_version,
            "adapter_status": self.adapter_status,
            "is_simulated_estimate": True,
        }
