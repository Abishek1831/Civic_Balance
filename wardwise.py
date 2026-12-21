"""WardWise reference allocation for a small synthetic pilot."""

import argparse
from dataclasses import dataclass
from itertools import combinations


@dataclass(frozen=True)
class Project:
    title: str
    ward: str
    cost: int  # Whole lakh rupees
    support: int  # All three indicators use a 0-100 scale
    need: int
    environment: int


PROJECTS = (
    Project("Park renewal", "Central", 6, 95, 30, 45),
    Project("Footpath repair", "Central", 4, 85, 40, 20),
    Project("Drain rehabilitation", "East", 6, 35, 98, 95),
    Project("Water storage repair", "North", 5, 40, 92, 85),
    Project("Waste collection point", "South", 4, 60, 80, 75),
)
WEIGHTS = {
    "Popularity": (100, 0, 0),
    "Need": (0, 100, 0),
    "Balanced": (30, 50, 20),
}


def allocate(projects, budget, policy, min_wards=0):
    if budget < 0 or min_wards < 0:
        raise ValueError("Budget and minimum ward count must be nonnegative")
    weights = WEIGHTS[policy]
    best = None
    best_rank = None
    for size in range(len(projects) + 1):
        for group in combinations(projects, size):
            cost = sum(p.cost for p in group)
            if cost > budget or len({p.ward for p in group}) < min_wards:
                continue
            score = sum(p.support * weights[0] + p.need * weights[1]
                        + p.environment * weights[2] for p in group)
            rank = (score, -cost)
            if best_rank is None or rank > best_rank:
                best, best_rank = group, rank
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=10, help="Budget in lakh rupees")
    parser.add_argument("--min-wards", type=int, default=2, help="Balanced scenario coverage floor")
    args = parser.parse_args()
    if min(args.budget, args.min_wards) < 0:
        parser.error("Inputs must be nonnegative")
    print("Synthetic pilot | Budget:", args.budget, "lakh INR")
    for policy in WEIGHTS:
        group = allocate(PROJECTS, args.budget, policy, args.min_wards if policy == "Balanced" else 0)
        print("\n" + policy)
        if group is None:
            print("Infeasible under the specified budget and coverage rule.")
            continue
        for p in group:
            print(f"  {p.title} ({p.ward}), {p.cost} lakh")
        spent = sum(p.cost for p in group)
        print(f"Spent {spent} lakh | Unspent {args.budget - spent} lakh | Wards {len({p.ward for p in group})}")


if __name__ == "__main__":
    main()
