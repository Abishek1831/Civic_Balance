import { SYNTHETIC_LEADERBOARD } from "./leaderboardFixtures";
import type {
  OptimizationComparisonResponse,
  OptimizationRunRequest,
  OptimizationScenarioResult,
} from "./types";

const WARD_PLANS_POOL = [
  ...SYNTHETIC_LEADERBOARD,
  {
    planId: "plan-w04-road",
    wardId: "ward-04",
    title: "Market Road & Footpath",
    authorName: "Ward 04 Traders",
    budgetPool: "municipal" as const,
    totalCostInr: 275000,
    supportVotes: 92,
    status: "submitted" as const,
    placements: [],
    scoreCard: {
      planId: "plan-w04-road",
      totalScore: 68.4,
      gatesPassed: true,
      gateFailures: [],
      components: [],
    },
    indicators: {
      householdsFloodedBefore: 120,
      householdsFloodedAfter: 105,
      waterShortageDaysBefore: 14,
      waterShortageDaysAfter: 14,
      wasteCoveragePercentBefore: 70,
      wasteCoveragePercentAfter: 70,
      canopyPercentBefore: 18,
      canopyPercentAfter: 18,
      roadLitPercentBefore: 75,
      roadLitPercentAfter: 75,
    },
  },
  {
    planId: "plan-w05-access",
    wardId: "ward-05",
    title: "Outer Settlement Waste & Lighting",
    authorName: "Ward 05 Residents",
    budgetPool: "municipal" as const,
    totalCostInr: 295000,
    supportVotes: 54,
    status: "submitted" as const,
    placements: [],
    scoreCard: {
      planId: "plan-w05-access",
      totalScore: 79.1,
      gatesPassed: true,
      gateFailures: [],
      components: [],
    },
    indicators: {
      householdsFloodedBefore: 240,
      householdsFloodedAfter: 150,
      waterShortageDaysBefore: 22,
      waterShortageDaysAfter: 16,
      wasteCoveragePercentBefore: 40,
      wasteCoveragePercentAfter: 82,
      canopyPercentBefore: 12,
      canopyPercentAfter: 18,
      roadLitPercentBefore: 35,
      roadLitPercentAfter: 84,
    },
  },
];

function pickPortfolio(
  sorted: typeof WARD_PLANS_POOL,
  budgetInr: number,
): typeof WARD_PLANS_POOL {
  const chosen: typeof WARD_PLANS_POOL = [];
  const usedWards = new Set<string>();
  let remaining = budgetInr;
  for (const plan of sorted) {
    if (usedWards.has(plan.wardId)) continue;
    if (plan.totalCostInr <= remaining) {
      chosen.push(plan);
      usedWards.add(plan.wardId);
      remaining -= plan.totalCostInr;
    }
  }
  return chosen;
}

function toScenarioResult(
  key: OptimizationScenarioResult["key"],
  label: string,
  objectiveSummary: string,
  plans: typeof WARD_PLANS_POOL,
): OptimizationScenarioResult {
  const totalCostInr = plans.reduce((s, p) => s + p.totalCostInr, 0);
  const householdsHelped = plans.reduce(
    (s, p) => s + Math.max(0, p.indicators.householdsFloodedBefore - p.indicators.householdsFloodedAfter),
    0,
  );
  const averagePlanScore =
    plans.length > 0
      ? Number((plans.reduce((s, p) => s + p.scoreCard.totalScore, 0) / plans.length).toFixed(1))
      : 0;
  return {
    key,
    label,
    objectiveSummary,
    totalCostInr,
    wardsCovered: new Set(plans.map((p) => p.wardId)).size,
    householdsHelped,
    averagePlanScore,
    selectedPlans: plans.map((p) => ({
      planId: p.planId,
      wardId: p.wardId,
      title: p.title,
      costInr: p.totalCostInr,
      planScore: p.scoreCard.totalScore,
      supportVotes: p.supportVotes,
    })),
  };
}

export function buildMockOptimization(
  req: OptimizationRunRequest,
): OptimizationComparisonResponse {
  // Minimum cost to cover `minHighNeedWards` distinct wards
  const cheapestPerWard = Object.values(
    WARD_PLANS_POOL.reduce<Record<string, number>>((acc, p) => {
      acc[p.wardId] = Math.min(acc[p.wardId] ?? Infinity, p.totalCostInr);
      return acc;
    }, {}),
  ).sort((a, b) => a - b);

  if (req.minHighNeedWards > cheapestPerWard.length) {
    return {
      feasible: false,
      budgetInr: req.budgetInr,
      minHighNeedWards: req.minHighNeedWards,
      infeasibilityReason: `Conflicting constraint: requested ${req.minHighNeedWards} wards, but only ${cheapestPerWard.length} wards have submitted plans.`,
      tradeoffExplanation: "Reduce the minimum ward coverage floor to a feasible count.",
      scenarios: [],
    };
  }

  const minBudgetNeeded = cheapestPerWard
    .slice(0, req.minHighNeedWards)
    .reduce((sum, c) => sum + c, 0);

  if (req.budgetInr < minBudgetNeeded) {
    return {
      feasible: false,
      budgetInr: req.budgetInr,
      minHighNeedWards: req.minHighNeedWards,
      infeasibilityReason: `Conflicting constraint: minimum coverage of ${req.minHighNeedWards} wards requires at least Rs ${(minBudgetNeeded / 100000).toFixed(2)} L, exceeding the Rs ${(req.budgetInr / 100000).toFixed(2)} L budget.`,
      tradeoffExplanation:
        "Increase the budget or lower the minimum high-need ward coverage floor.",
      scenarios: [],
    };
  }

  const bySupport = [...WARD_PLANS_POOL].sort((a, b) => b.supportVotes - a.supportVotes);
  const byNeed = [...WARD_PLANS_POOL].sort(
    (a, b) =>
      b.indicators.householdsFloodedBefore -
      b.indicators.householdsFloodedAfter -
      (a.indicators.householdsFloodedBefore - a.indicators.householdsFloodedAfter),
  );
  const byBalanced = [...WARD_PLANS_POOL].sort(
    (a, b) => b.scoreCard.totalScore - a.scoreCard.totalScore,
  );

  const scenA = toScenarioResult(
    "A_popularity",
    "Scenario A · Popularity",
    "Maximizes total community support votes within budget.",
    pickPortfolio(bySupport, req.budgetInr),
  );
  const scenB = toScenarioResult(
    "B_need",
    "Scenario B · Need Only",
    "Maximizes raw simulated flood/need reduction.",
    pickPortfolio(byNeed, req.budgetInr),
  );
  const scenC = toScenarioResult(
    "C_balanced",
    "Scenario C · Balanced WARDWISE (Recommended)",
    "Blends Plan Score, equity reach, environment, and minimum ward coverage.",
    pickPortfolio(byBalanced, req.budgetInr),
  );

  return {
    feasible: true,
    budgetInr: req.budgetInr,
    minHighNeedWards: req.minHighNeedWards,
    tradeoffExplanation:
      "Scenario A funds popular road/park requests first, Scenario B chases raw flood reduction, while Scenario C (Balanced WARDWISE) achieves higher average Plan Score and broader multi-ward fairness within the same budget.",
    scenarios: [scenA, scenB, scenC],
  };
}
