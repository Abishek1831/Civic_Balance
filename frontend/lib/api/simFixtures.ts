import { buildSyntheticWardGrid, INTERVENTION_CATALOGUE } from "./builderFixtures";
import { SYNTHETIC_WARDS } from "./fixtures";
import type { PlanInput, ScoreCard, ScoreComponent, SimResult } from "./types";

export function buildMockSimResult(planId: string, plan: PlanInput): SimResult {
  const grid = buildSyntheticWardGrid(plan.wardId);
  const byId = new Map(INTERVENTION_CATALOGUE.map((c) => [c.id, c]));

  let floodCapacity = 0;
  let waterCapacity = 0;
  let wasteCapacity = 0;
  let greenCapacity = 0;
  let lightCapacity = 0;

  for (const p of plan.placements) {
    const item = byId.get(p.interventionId);
    if (!item) continue;
    if (item.category === "flood") floodCapacity += item.capacity;
    if (item.category === "water") waterCapacity += item.capacity;
    if (item.category === "waste") wasteCapacity += item.capacity;
    if (item.category === "green") greenCapacity += item.capacity;
    if (item.category === "lighting") lightCapacity += item.capacity;
  }

  // Generate 5 time-stepped water-depth frames (m) for the replay
  const frameCount = 5;
  const waterDepthFrames: number[][][] = [];
  const floodReductionFactor = Math.min(0.75, floodCapacity / 260);

  for (let t = 0; t < frameCount; t++) {
    const stormProgress = t <= 2 ? (t + 1) / 3 : Math.max(0.35, 1 - (t - 2) * 0.25);
    const frame: number[][] = [];
    for (let y = 0; y < grid.height; y++) {
      const row: number[] = [];
      for (let x = 0; x < grid.width; x++) {
        const isBasin = grid.layers.landUse[y][x] === "flood_basin";
        const baseDepth = isBasin ? 0.65 * stormProgress : 0.12 * stormProgress;
        // Local drain/bio-swale relief within 3 tiles
        const localRelief = plan.placements.some(
          (p) =>
            (p.interventionId === "storm-drain" || p.interventionId === "bio-swale") &&
            Math.hypot(p.x - x, p.y - y) <= 3,
        )
          ? 0.65
          : floodReductionFactor;
        const afterDepth = Math.max(0, Number((baseDepth * (1 - localRelief)).toFixed(2)));
        row.push(afterDepth);
      }
      frame.push(row);
    }
    waterDepthFrames.push(frame);
  }

  const householdsFloodedBefore = 340;
  const householdsFloodedAfter = Math.max(
    45,
    Math.round(householdsFloodedBefore * (1 - floodReductionFactor)),
  );
  const waterShortageDaysBefore = 28;
  const waterShortageDaysAfter = Math.max(
    4,
    Math.round(waterShortageDaysBefore - Math.min(20, waterCapacity / 8)),
  );

  return {
    planId,
    isSimulatedEstimate: true,
    indicators: {
      householdsFloodedBefore,
      householdsFloodedAfter,
      waterShortageDaysBefore,
      waterShortageDaysAfter,
      wasteCoveragePercentBefore: 54,
      wasteCoveragePercentAfter: Math.min(98, 54 + Math.round(wasteCapacity / 6)),
      canopyPercentBefore: 14,
      canopyPercentAfter: Math.min(42, 14 + Math.round(greenCapacity / 10)),
      roadLitPercentBefore: 62,
      roadLitPercentAfter: Math.min(99, 62 + Math.round(lightCapacity / 4)),
    },
    waterDepthFrames,
  };
}

export function buildMockScoreCard(planId: string, plan: PlanInput, sim: SimResult): ScoreCard {
  const ward = SYNTHETIC_WARDS.find((w) => w.id === plan.wardId) ?? SYNTHETIC_WARDS[0];
  const byId = new Map(INTERVENTION_CATALOGUE.map((c) => [c.id, c]));
  const totalCost = plan.placements.reduce(
    (sum, p) => sum + (byId.get(p.interventionId)?.costInr ?? 0),
    0,
  );
  const budget = plan.budgetPool === "csr" ? ward.csrPoolInr : ward.municipalBudgetInr;

  const floodDrop =
    sim.indicators.householdsFloodedBefore - sim.indicators.householdsFloodedAfter;
  const impactScore = Math.min(100, Math.round(40 + floodDrop * 0.22));
  const feasibilityScore =
    totalCost <= budget ? Math.max(55, Math.round(95 - (totalCost / Math.max(1, budget)) * 25)) : 20;
  const equityScore = Math.min(100, Math.round(52 + ward.needIndex * 38));
  const envScore = Math.min(
    100,
    Math.round(
      45 +
        (sim.indicators.canopyPercentAfter - sim.indicators.canopyPercentBefore) * 2 +
        (sim.indicators.waterShortageDaysBefore - sim.indicators.waterShortageDaysAfter) * 1.5,
    ),
  );
  const supportScore = 60;

  const components: ScoreComponent[] = [
    {
      key: "impact",
      label: "Impact",
      score: impactScore,
      weight: 0.35,
      weightedContribution: Number((impactScore * 0.35).toFixed(1)),
      explanation: `Reduces simulated flood-affected households from ${sim.indicators.householdsFloodedBefore} to ${sim.indicators.householdsFloodedAfter}.`,
      assumption: "Weighted by baseline ward need per rupee spent under design storm.",
    },
    {
      key: "feasibility",
      label: "Feasibility",
      score: feasibilityScore,
      weight: 0.25,
      weightedContribution: Number((feasibilityScore * 0.25).toFixed(1)),
      explanation: `Uses ${Math.round((totalCost / Math.max(1, budget)) * 100)}% of the ${plan.budgetPool} budget across ${plan.placements.length} placements.`,
      assumption: "Assumes up to 3 concurrent builder crews and public land readiness.",
    },
    {
      key: "equity",
      label: "Equity",
      score: equityScore,
      weight: 0.2,
      weightedContribution: Number((equityScore * 0.2).toFixed(1)),
      explanation: "Directs drainage and basic service upgrades toward high-need lowland households.",
      assumption: "Measured by infrastructure access need only (never demographic attributes).",
    },
    {
      key: "environment",
      label: "Environment",
      score: envScore,
      weight: 0.1,
      weightedContribution: Number((envScore * 0.1).toFixed(1)),
      explanation: `Improves water shortage days (${sim.indicators.waterShortageDaysBefore} → ${sim.indicators.waterShortageDaysAfter}) and canopy (${sim.indicators.canopyPercentBefore}% → ${sim.indicators.canopyPercentAfter}%).`,
      assumption: "Uses municipal runoff and dry-spell storage norms.",
    },
    {
      key: "support",
      label: "Community Support",
      score: supportScore,
      weight: 0.1,
      weightedContribution: Number((supportScore * 0.1).toFixed(1)),
      explanation: "Quadratic endorsement weight is capped at 10% of the total score.",
      assumption: "Prevents popularity from overriding documented community need.",
    },
  ];

  const totalScore = Number(
    components.reduce((sum, c) => sum + c.weightedContribution, 0).toFixed(1),
  );

  return {
    planId,
    totalScore,
    gatesPassed: totalCost <= budget && plan.placements.length > 0,
    gateFailures: totalCost > budget ? ["Exceeds ward budget"] : [],
    components,
  };
}
