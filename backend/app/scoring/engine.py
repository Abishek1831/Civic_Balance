from __future__ import annotations

from typing import Any


class ReferenceScoringAdapter:
    """Deterministic 5-component weighted scorer reading weights from config/rubric.yaml."""

    adapter_status = "reference_fallback_awaiting_m4"

    def score(
        self,
        plan: dict[str, Any],
        sim: dict[str, Any],
        ward: dict[str, Any],
        validation: dict[str, Any],
        rubric: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        support_votes: int,
    ) -> dict[str, Any]:
        weights_cfg: dict[str, dict[str, Any]] = rubric.get("weights", {})
        ind = sim.get("indicators", {})
        placements = plan.get("placements", [])

        total_cost = int(validation.get("total_cost_inr", 0))
        budget_limit = max(1, int(validation.get("budget_limit_inr", 1)))
        need_index = float(ward.get("need_index", 0.7))

        # 1. Impact (0-100): improvement across flood, water, waste, canopy, lighting, access weighted by need
        flood_before = max(1, int(ind.get("households_flooded_before", 1)))
        flood_drop_pct = max(
            0.0, (flood_before - int(ind.get("households_flooded_after", flood_before))) / flood_before
        )
        water_before = max(1, int(ind.get("water_shortage_days_before", 1)))
        water_drop_pct = max(
            0.0, (water_before - int(ind.get("water_shortage_days_after", water_before))) / water_before
        )
        waste_gain = (
            max(
                0.0,
                float(ind.get("waste_coverage_percent_after", 0)) - float(ind.get("waste_coverage_percent_before", 0)),
            )
            / 100.0
        )
        canopy_gain = (
            max(0.0, float(ind.get("canopy_percent_after", 0)) - float(ind.get("canopy_percent_before", 0))) / 25.0
        )
        lit_gain = (
            max(0.0, float(ind.get("road_lit_percent_after", 0)) - float(ind.get("road_lit_percent_before", 0))) / 40.0
        )
        access_gain = (
            max(
                0.0,
                float(ind.get("access_coverage_percent_after", 0))
                - float(ind.get("access_coverage_percent_before", 0)),
            )
            / 40.0
        )

        raw_improvement = (
            flood_drop_pct * 45.0
            + water_drop_pct * 25.0
            + waste_gain * 20.0
            + canopy_gain * 15.0
            + lit_gain * 12.0
            + access_gain * 12.0
        )
        cost_lakh = max(0.5, total_cost / 100000.0)
        efficiency_factor = min(1.3, 1.0 + (0.3 / max(1.0, cost_lakh / 3.0)))
        impact_score = round(
            max(0.0, min(100.0, 20.0 + raw_improvement * (0.65 + 0.55 * need_index) * efficiency_factor)), 1
        )

        # 2. Feasibility (0-100): cost vs budget, build time vs crews, maintenance burden
        maint_penalty = 0.0
        max_days = 0
        for p in placements:
            item = catalogue_by_id.get(p["intervention_id"])
            if not item:
                continue
            max_days = max(max_days, int(item.get("build_time_days", 0)))
            load = item.get("maintenance_load", "medium")
            maint_penalty += 1.5 if load == "low" else (3.5 if load == "medium" else 6.0)
        utilization = total_cost / budget_limit
        if total_cost <= budget_limit and placements:
            feasibility_score = max(
                25.0, 96.0 - utilization * 22.0 - min(20.0, maint_penalty) - min(12.0, max_days * 0.35)
            )
        else:
            feasibility_score = 15.0 if placements else 0.0
        feasibility_score = round(max(0.0, min(100.0, feasibility_score)), 1)

        # 3. Equity (0-100): service/infrastructure need reach only
        equity_reach = float(ind.get("equity_reach_percent", 0.0))
        equity_score = round(max(0.0, min(100.0, (equity_reach * 0.6 + need_index * 40.0) if placements else 0.0)), 1)

        # 4. Environment (0-100): water saved, canopy, waste diverted, flood resilience
        env_score = round(
            max(
                0.0,
                min(
                    100.0,
                    30.0 + flood_drop_pct * 30.0 + water_drop_pct * 25.0 + canopy_gain * 35.0 + waste_gain * 20.0
                    if placements
                    else 0.0,
                ),
            ),
            1,
        )

        # 5. Community support (0-100): quadratic endorsement normalized and capped at 10% weight
        voting_cfg = rubric.get("voting_rules", {})
        support_cap = max(1, int(voting_cfg.get("support_normalization_cap_votes", 100)))
        support_score = round(max(0.0, min(100.0, (max(0, support_votes) / support_cap) * 100.0)), 1)

        specs = [
            (
                "impact",
                impact_score,
                f"Reduces simulated flood-affected households from {ind.get('households_flooded_before', 0)} to "
                f"{ind.get('households_flooded_after', 0)} and water shortage days from "
                f"{ind.get('water_shortage_days_before', 0)} to {ind.get('water_shortage_days_after', 0)}.",
                "Weighted by baseline ward need per rupee spent under the selected design event.",
            ),
            (
                "feasibility",
                feasibility_score,
                f"Uses {round(utilization * 100)}% of the {plan.get('budget_pool', 'municipal')} pool "
                f"across {len(placements)} placements (max build duration {max_days} days).",
                "Reflects budget headroom, concurrent crew capacity, and ongoing maintenance load.",
            ),
            (
                "equity",
                equity_score,
                f"Estimated equity reach is {equity_reach:.1f}% for a ward with need index {need_index:.2f}.",
                "Measured strictly by infrastructure and service access deficit, never demographic identity.",
            ),
            (
                "environment",
                env_score,
                f"Canopy changes {ind.get('canopy_percent_before', 0)}% → {ind.get('canopy_percent_after', 0)}% "
                f"and waste coverage {ind.get('waste_coverage_percent_before', 0)}% → {ind.get('waste_coverage_percent_after', 0)}%.",
                "Combines water conservation, canopy cooling, waste diversion, and flood attenuation.",
            ),
            (
                "support",
                support_score,
                f"Reflects {max(0, support_votes)} quadratic endorsement vote(s), capped at rubric weight.",
                "Community support is capped at 10% so popularity cannot override documented need.",
            ),
        ]

        components: list[dict[str, Any]] = []
        total_score = 0.0
        for key, comp_score, explanation, assumption in specs:
            w_meta = weights_cfg.get(key, {})
            weight = float(w_meta.get("weight", 0.2))
            label = str(w_meta.get("label", key.capitalize()))
            contrib = round(comp_score * weight, 2)
            total_score += contrib
            components.append(
                {
                    "key": key,
                    "label": label,
                    "score": comp_score,
                    "weight": weight,
                    "weighted_contribution": contrib,
                    "explanation": explanation,
                    "assumption": assumption,
                }
            )

        gate_failures = list(validation.get("gate_failures", []))
        gates_passed = bool(validation.get("valid", False))

        return {
            "plan_id": plan["id"],
            "total_score": round(max(0.0, min(100.0, total_score)), 1),
            "gates_passed": gates_passed,
            "gate_failures": gate_failures,
            "rubric_version": str(rubric.get("version", "0.1.0-bootstrap")),
            "adapter_status": self.adapter_status,
            "components": components,
        }
