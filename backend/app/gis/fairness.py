from __future__ import annotations

from typing import Any, Dict, List


def compute_gini(values: List[float]) -> float:
    """Compute standard Gini coefficient in [0.0, 1.0]. Equal values return 0.0."""
    if not values:
        return 0.0
    clean = [max(0.0, float(v)) for v in values]
    total = sum(clean)
    if total == 0.0:
        return 0.0
    sorted_vals = sorted(clean)
    n = len(sorted_vals)
    weighted_sum = sum((i + 1) * val for i, val in enumerate(sorted_vals))
    return round((2.0 * weighted_sum) / (n * total) - (n + 1.0) / n, 4)


def compute_top2_spend_share(spends: List[float]) -> float:
    """Fraction of total spending concentrated in the top 2 wards."""
    total = sum(max(0.0, float(s)) for s in spends)
    if total == 0.0:
        return 0.0
    top2 = sum(sorted([max(0.0, float(s)) for s in spends], reverse=True)[:2])
    return round(top2 / total, 4)


def compute_fairness_audit(
    wards: List[Dict[str, Any]],
    selected_plans: List[Dict[str, Any]],
    scenario_name: str = "C_balanced",
) -> Dict[str, Any]:
    """Compute geographic fairness audit metrics and imbalance warnings across all wards."""
    spend_by_ward: Dict[str, int] = {w["id"]: 0 for w in wards}
    for p in selected_plans:
        wid = p.get("ward_id")
        if wid in spend_by_ward:
            spend_by_ward[wid] += int(p.get("total_cost_inr", 0))

    total_spend = sum(spend_by_ward.values())
    total_need = sum(float(w["need_index"]) for w in wards) or 1.0

    ward_rows: List[Dict[str, Any]] = []
    unfunded_high_need: List[str] = []
    low_need_funded_ids: List[str] = []
    coverage_values: List[float] = []

    for w in wards:
        wid = w["id"]
        spend = spend_by_ward[wid]
        spend_share = (spend / total_spend) if total_spend > 0 else 0.0
        need_share = float(w["need_index"]) / total_need
        ncr = round(spend_share / need_share, 3) if need_share > 0 else 0.0
        funded = spend > 0
        if w.get("is_high_need") and not funded:
            unfunded_high_need.append(wid)
        if not w.get("is_high_need") and funded:
            low_need_funded_ids.append(wid)

        # Simple post-plan service coverage proxy
        coverage_proxy = min(100.0, (1.0 - float(w["need_index"]) * 0.6) * 100.0 + (22.0 if funded else 0.0))
        coverage_values.append(round(coverage_proxy, 2))

        ward_rows.append({
            "ward_id": wid,
            "ward_name": w["name"],
            "is_high_need": bool(w.get("is_high_need", False)),
            "need_index": float(w["need_index"]),
            "spend_inr": spend,
            "spend_share": round(spend_share, 4),
            "need_share": round(need_share, 4),
            "need_coverage_ratio": ncr,
            "funded": funded,
            "coverage_proxy_pct": round(coverage_proxy, 1),
        })

    gini = compute_gini(coverage_values)
    top2_share = compute_top2_spend_share(list(spend_by_ward.values()))

    warnings: List[Dict[str, str]] = []
    if unfunded_high_need:
        warnings.append({
            "code": "UNFUNDED_HIGH_NEED",
            "severity": "high",
            "message": f"{len(unfunded_high_need)} high-need ward(s) have no funded plan: {', '.join(unfunded_high_need)}.",
        })
    if top2_share > 0.65:
        warnings.append({
            "code": "TOP2_CONCENTRATION",
            "severity": "medium",
            "message": f"Top 2 wards receive {top2_share * 100:.1f}% of total spend (threshold: 65%).",
        })
    if unfunded_high_need and low_need_funded_ids:
        warnings.append({
            "code": "POPULARITY_NEED_GAP",
            "severity": "high",
            "message": (
                f"Lower-need ward(s) ({', '.join(low_need_funded_ids)}) received funding "
                f"while high-need ward(s) ({', '.join(unfunded_high_need)}) remain unfunded."
            ),
        })

    return {
        "scenario": scenario_name,
        "total_spend_inr": total_spend,
        "gini_coverage": gini,
        "top2_spend_share": top2_share,
        "unfunded_high_need_wards": unfunded_high_need,
        "warnings": warnings,
        "wards": ward_rows,
        "synthetic_label": True,
    }
