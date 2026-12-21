"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { CityLeafletMap } from "@/components/fairness/CityLeafletMap";
import { getApiClient } from "@/lib/api/client";
import type { FairnessAuditResponse, OptimizationComparisonResponse } from "@/lib/api/types";

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

export default function FairnessAuditPage() {
  const [whatIfLakhs, setWhatIfLakhs] = useState(10);
  const [layerMode, setLayerMode] = useState<"selected" | "all">("selected");
  const [audit, setAudit] = useState<FairnessAuditResponse | null>(null);
  const [baselineOpt, setBaselineOpt] = useState<OptimizationComparisonResponse | null>(null);
  const [whatIfOpt, setWhatIfOpt] = useState<OptimizationComparisonResponse | null>(null);

  useEffect(() => {
    let active = true;
    const api = getApiClient();
    api.runOptimization({ budgetInr: 10 * 100000, minHighNeedWards: 0 }).then((res) => {
      if (active) setBaselineOpt(res);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    const api = getApiClient();
    const budgetInr = whatIfLakhs * 100000;
    Promise.all([
      api.getFairnessAudit(budgetInr),
      api.runOptimization({ budgetInr, minHighNeedWards: 0 }),
    ]).then(([fairnessRes, optRes]) => {
      if (!active) return;
      setAudit(fairnessRes);
      setWhatIfOpt(optRes);
    });
    return () => {
      active = false;
    };
  }, [whatIfLakhs]);

  const baseBalanced = baselineOpt?.scenarios.find((s) => s.key === "C_balanced");
  const whatIfBalanced = whatIfOpt?.scenarios.find((s) => s.key === "C_balanced");
  const basePlanIds = new Set(baseBalanced?.selectedPlans.map((p) => p.planId) ?? []);
  const newlyFundedPlans =
    whatIfBalanced?.selectedPlans.filter((p) => !basePlanIds.has(p.planId)) ?? [];
  const extraHouseholds =
    (whatIfBalanced?.householdsHelped ?? 0) - (baseBalanced?.householdsHelped ?? 0);

  return (
    <RoleGuard allowedRoles={["municipal", "analyst"]}>
      <AppShell
        title="Fairness Audit & What-If Budget"
        subtitle="Inspect geographic fairness metrics, imbalance warnings, and how budget changes affect ward coverage."
      >
        {/* What-If Budget Slider */}
        <section className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-[var(--foreground)]">
                What-If Budget Slider
              </h2>
              <p className="text-xs text-[var(--civic-slate-600)]">
                Adjust total municipal budget to see newly funded plans and extra households served.
              </p>
            </div>
            <span className="rounded-full bg-[var(--civic-green-100)] px-3 py-1 text-sm font-bold text-[var(--civic-green-800)]">
              Rs {whatIfLakhs} lakh
            </span>
          </div>

          <input
            aria-label="What-if budget slider"
            type="range"
            min={5}
            max={75}
            step={5}
            value={whatIfLakhs}
            onChange={(e) => setWhatIfLakhs(Number(e.target.value))}
            className="mt-4 w-full"
          />

          <div
            className="mt-3 flex flex-wrap gap-4 text-xs text-[var(--civic-slate-600)]"
            data-testid="what-if-summary"
          >
            <span>
              Funded plans:{" "}
              <strong className="text-[var(--foreground)]">
                {whatIfBalanced?.selectedPlans.length ?? 0}
              </strong>
            </span>
            <span>
              Newly funded vs Rs 10 L baseline:{" "}
              <strong className="text-[var(--civic-green-700)]">
                {newlyFundedPlans.length} plan(s)
              </strong>
            </span>
            <span>
              Extra households served:{" "}
              <strong className="text-[var(--civic-green-700)]">
                {extraHouseholds >= 0 ? `+${extraHouseholds}` : extraHouseholds} (Simulated)
              </strong>
            </span>
          </div>
        </section>

        {audit && (
          <div className="mt-5 grid gap-5 lg:grid-cols-3">
            {/* City Leaflet Map */}
            <section className="lg:col-span-2 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-[var(--foreground)]">
                  City Ward Need Choropleth (Synthetic)
                </h2>
                <div className="flex rounded-lg bg-[var(--civic-green-50)] p-1 text-xs font-medium">
                  <button
                    type="button"
                    aria-pressed={layerMode === "selected"}
                    onClick={() => setLayerMode("selected")}
                    className={`rounded px-2.5 py-1 ${
                      layerMode === "selected"
                        ? "bg-[var(--civic-green-600)] text-white"
                        : "text-[var(--civic-slate-600)]"
                    }`}
                  >
                    Selected Plans
                  </button>
                  <button
                    type="button"
                    aria-pressed={layerMode === "all"}
                    onClick={() => setLayerMode("all")}
                    className={`rounded px-2.5 py-1 ${
                      layerMode === "all"
                        ? "bg-[var(--civic-green-600)] text-white"
                        : "text-[var(--civic-slate-600)]"
                    }`}
                  >
                    All Plans
                  </button>
                </div>
              </div>

              <CityLeafletMap wards={audit.wards} layerMode={layerMode} />
            </section>

            {/* Fairness Metrics & Imbalance Warnings */}
            <aside className="space-y-4">
              <div className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
                <h2 className="text-sm font-bold uppercase tracking-wide text-[var(--civic-slate-600)]">
                  Fairness Metrics
                </h2>
                <dl className="mt-3 space-y-2 text-sm">
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Coverage Gini</dt>
                    <dd className="font-bold">{audit.giniCoverage}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Top-2 Ward Spend Share</dt>
                    <dd className="font-bold">{audit.top2SpendSharePercent}%</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Unfunded High-Need Wards</dt>
                    <dd className="font-bold">{audit.unfundedHighNeedWards.length}</dd>
                  </div>
                </dl>
              </div>

              <div
                data-testid="fairness-warnings"
                className="rounded-xl border border-amber-300 bg-amber-50 p-4"
              >
                <h2 className="text-xs font-bold uppercase tracking-wide text-amber-900">
                  Imbalance Warnings
                </h2>
                {audit.warnings.length === 0 ? (
                  <p className="mt-2 text-xs text-emerald-800">
                    ✓ No severe geographic fairness imbalances detected at this budget.
                  </p>
                ) : (
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-amber-900">
                    {audit.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
                <h2 className="text-xs font-bold uppercase tracking-wide text-[var(--civic-slate-600)]">
                  Per-Ward Spend
                </h2>
                <ul className="mt-2 space-y-1.5 text-xs">
                  {audit.wards.map((w) => (
                    <li key={w.wardId} className="flex justify-between">
                      <span>
                        {w.code} (Need {Math.round(w.needIndex * 100)}%)
                      </span>
                      <span className="font-medium">{formatLakhs(w.fundedSpendInr)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </aside>
          </div>
        )}
      </AppShell>
    </RoleGuard>
  );
}
