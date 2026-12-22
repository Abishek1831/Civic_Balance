from __future__ import annotations

from typing import Any, Dict, List


_ISSUE_KEYWORDS = {
    "water": ["rainwater", "tank", "water", "shortage", "recharge", "pit", "தண்ணீர்", "தொட்டி", "வறட்சி"],
    "flood": ["drain", "flood", "waterlog", "storm", "rain ", "heavy rain", "வெள்ளம்", "வடிகால்", "மழைநீர்"],
    "waste": ["waste", "garbage", "compost", "clean", "குப்பை", "உரம்", "தூய்மை"],
    "heat_green": ["tree", "park", "shade", "heat", "canopy", "மரம்", "பூங்கா", "வெப்பம்"],
    "lighting": ["light", "dark", "lamp", "safety", "விளக்கு", "இருட்டு", "பாதுகாப்பு"],
    "access": ["road", "footpath", "toilet", "sanitation", "walk", "சாலை", "நடைபாதை", "கழிப்பிடம்"],
}


def classify_comment_theme(text: str) -> str:
    """Rule-based multilingual (English/Tamil) theme classifier (local fallback, no external API needed)."""
    low = (text or "").lower()
    # Check flood-specific Tamil phrase before generic water matching
    if any(kw in low for kw in ["வடிகால்", "வெள்ளம்", "drain", "flood", "waterlog", "storm"]):
        return "flood"
    for theme, kws in _ISSUE_KEYWORDS.items():
        if any(kw in low for kw in kws):
            return theme
    return "general"


def summarize_comments(comments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Group multilingual comments into themes with counts and linked IDs."""
    groups: Dict[str, List[str]] = {}
    for c in comments:
        theme = c.get("theme") or classify_comment_theme(c.get("text", ""))
        groups.setdefault(theme, []).append(c.get("id", ""))
    return {
        "mode": "rule_based_local_fallback",
        "total_comments": len(comments),
        "themes": [
            {"theme": theme, "count": len(ids), "comment_ids": ids}
            for theme, ids in sorted(groups.items(), key=lambda kv: -len(kv[1]))
        ],
    }


def detect_duplicate_plans(
    new_placements: List[Dict[str, Any]],
    existing_plans: List[Dict[str, Any]],
    threshold: float = 0.90,
) -> List[str]:
    """Flag near-identical plans using Jaccard similarity on placed (type, x, y) tuples."""
    new_set = {(p["type"], int(p["x"]), int(p["y"])) for p in new_placements}
    if not new_set:
        return []
    dups: List[str] = []
    for plan in existing_plans:
        ex_set = {(p["type"], int(p["x"]), int(p["y"])) for p in plan.get("placements", [])}
        if not ex_set:
            continue
        jaccard = len(new_set & ex_set) / len(new_set | ex_set)
        if jaccard >= threshold:
            dups.append(plan["id"])
    return dups


def explain_ranking_tradeoff(top_plan: Dict[str, Any], runner_up: Dict[str, Any]) -> str:
    """Generate a plain-language trade-off explanation between two ranked plans."""
    t_score = top_plan.get("score_card", {}).get("total_score", 0.0)
    r_score = runner_up.get("score_card", {}).get("total_score", 0.0)
    t_votes = top_plan.get("support_votes", 0)
    r_votes = runner_up.get("support_votes", 0)
    if r_votes > t_votes:
        return (
            f"'{top_plan['title']}' ({t_score}/100) ranks above '{runner_up['title']}' ({r_score}/100) "
            f"even with fewer endorsements ({t_votes} vs {r_votes}) because impact, feasibility, and equity carry 80% of the score."
        )
    return (
        f"'{top_plan['title']}' ({t_score}/100) leads '{runner_up['title']}' ({r_score}/100) on overall weighted score."
    )
