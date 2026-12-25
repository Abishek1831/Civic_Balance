import { SYNTHETIC_WARDS } from "./fixtures";
import { buildMockOptimization } from "./optimizerFixtures";
import type { FairnessAuditResponse, FairnessWardMetric } from "./types";

const WARD_CITY_BOUNDS: Record<
  string,
  { south: number; north: number; west: number; east: number }
> = {
  "ward-01": { south: 13.04, north: 13.046, west: 80.22, east: 80.228 },
  "ward-02": { south: 13.04, north: 13.046, west: 80.228, east: 80.236 },
  "ward-03": { south: 13.04, north: 13.046, west: 80.236, east: 80.244 },
  "ward-04": { south: 13.046, north: 13.052, west: 80.22, east: 80.228 },
  "ward-05": { south: 12.98265, north: 13.012229, west: 80.20708, east: 80.243823 },
};

export function buildMockFairnessAudit(budgetInr: number): FairnessAuditResponse {
  const opt = buildMockOptimization({ budgetInr, minHighNeedWards: 0 });
  const balanced = opt.scenarios.find((s) => s.key === "C_balanced");
  const selectedByWard = new Map<string, number>();
  for (const p of balanced?.selectedPlans ?? []) {
    selectedByWard.set(p.wardId, (selectedByWard.get(p.wardId) ?? 0) + p.costInr);
  }

  const wards: FairnessWardMetric[] = SYNTHETIC_WARDS.map((w) => {
    const spend = selectedByWard.get(w.id) ?? 0;
    const selectedCount = spend > 0 ? 1 : 0;
    const totalCount = w.id === "ward-01" ? 3 : 1;
    const ratio = spend > 0 ? Number(Math.min(1, (spend / 600000) * (1 / Math.max(0.4, w.needIndex))).toFixed(2)) : 0;
    return {
      wardId: w.id,
      code: w.code,
      name: w.name,
      needIndex: w.needIndex,
      fundedSpendInr: spend,
      needCoverageRatio: ratio,
      totalPlansCount: totalCount,
      selectedPlansCount: selectedCount,
      bounds: WARD_CITY_BOUNDS[w.id] ?? WARD_CITY_BOUNDS["ward-01"],
    };
  });

  const totalSpend = wards.reduce((s, w) => s + w.fundedSpendInr, 0);
  const sortedSpends = [...wards].map((w) => w.fundedSpendInr).sort((a, b) => b - a);
  const top2Spend = (sortedSpends[0] ?? 0) + (sortedSpends[1] ?? 0);
  const top2SpendSharePercent =
    totalSpend > 0 ? Math.round((top2Spend / totalSpend) * 100) : 0;

  const unfundedHighNeedWards = wards
    .filter((w) => w.needIndex >= 0.75 && w.selectedPlansCount === 0)
    .map((w) => w.name);

  // Simple Gini estimate over ward coverage ratios
  const ratios = wards.map((w) => w.needCoverageRatio);
  const mean = ratios.reduce((s, r) => s + r, 0) / ratios.length;
  let diffSum = 0;
  for (const a of ratios) {
    for (const b of ratios) {
      diffSum += Math.abs(a - b);
    }
  }
  const giniCoverage =
    mean > 0 ? Number((diffSum / (2 * ratios.length * ratios.length * mean)).toFixed(2)) : 1;

  const warnings: string[] = [];
  if (unfundedHighNeedWards.length > 0) {
    warnings.push(
      `High-need wards with zero funded plans: ${unfundedHighNeedWards.join(", ")}.`,
    );
  }
  if (top2SpendSharePercent >= 65) {
    warnings.push(
      `Spend concentrated in top 2 wards (${top2SpendSharePercent}% of funded budget).`,
    );
  }
  if (budgetInr < 1500000) {
    warnings.push("Popularity-vs-need gap: low budget leaves outer underserved wards uncovered.");
  }

  return {
    budgetInr,
    giniCoverage,
    top2SpendSharePercent,
    unfundedHighNeedWards,
    warnings,
    wards,
  };
}
