"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type { OptimizationComparisonResponse } from "@/lib/api/types";

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

export default function OptimizerPage() {
  const [budgetLakhs, setBudgetLakhs] = useState(50);
  const [minHighNeedWards, setMinHighNeedWards] = useState(3);
  const [result, setResult] = useState<OptimizationComparisonResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function executeOptimization(nextBudgetLakhs: number, nextMinWards: number) {
    setRunning(true);
    setError(null);
    try {
      const res = await getApiClient().runOptimization({
        budgetInr: Math.round(nextBudgetLakhs * 100000),
        minHighNeedWards: nextMinWards,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Optimization failed.");
    } finally {
      setRunning(false);
    }
  }

  useEffect(() => {
    let active = true;
    getApiClient()
      .runOptimization({
        budgetInr: 50 * 100000,
        minHighNeedWards: 3,
      })
      .then((res) => {
        if (active) setResult(res);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Optimization failed.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <RoleGuard allowedRoles={["municipal", "analyst"]}>
      <AppShell
        title="WARDWISE Portfolio Optimizer"
        subtitle="Compare Scenarios A (Popularity), B (Need), and C (Balanced WARDWISE) across all wards."
      >
        {/* Controls */}
        <section className="flex flex-wrap items-end justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
          <div className="flex flex-wrap items-end gap-4">
            <label className="text-xs font-medium text-[var(--civic-slate-600)]">
              Total budget (Rs lakh)
              <input
                aria-label="Total budget in lakhs"
                type="number"
                min={1}
                max={200}
                value={budgetLakhs}
                onChange={(e) => setBudgetLakhs(Math.max(1, Number(e.target.value) || 1))}
                className="mt-1 block w-32 rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-sm text-[var(--foreground)]"
              />
            </label>

            <label className="text-xs font-medium text-[var(--civic-slate-600)]">
              Min high-need wards
              <input
                aria-label="Minimum high-need wards"
                type="number"
                min={0}
                max={5}
                value={minHighNeedWards}
                onChange={(e) =>
                  setMinHighNeedWards(Math.max(0, Math.min(5, Number(e.target.value) || 0)))
                }
                className="mt-1 block w-32 rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-sm text-[var(--foreground)]"
              />
            </label>
          </div>

          <button
            type="button"
            disabled={running}
            onClick={() => executeOptimization(budgetLakhs, minHighNeedWards)}
            className="rounded-lg bg-[var(--civic-green-600)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-50"
          >
            {running ? "Running..." : "Run WARDWISE Optimizer"}
          </button>
        </section>

        {error && (
          <div role="alert" className="mt-4 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-800">
            {error}
          </div>
        )}

        {result && !result.feasible && (
          <section
            data-testid="infeasibility-banner"
            className="mt-5 rounded-xl border border-red-300 bg-red-50 p-5 text-red-900"
          >
            <p className="text-xs font-bold uppercase tracking-wide text-red-700">
              Infeasible Portfolio Constraints
            </p>
            <p className="mt-1 text-base font-semibold">{result.infeasibilityReason}</p>
            <p className="mt-1 text-sm text-red-800">{result.tradeoffExplanation}</p>
          </section>
        )}

        {result && result.feasible && (
          <div className="mt-5 space-y-5">
            <div className="rounded-xl border border-[var(--civic-green-600)]/40 bg-[var(--civic-green-50)] p-4">
              <p className="text-xs font-bold uppercase tracking-wide text-[var(--civic-green-800)]">
                Why Scenario C Differs from A and B
              </p>
              <p className="mt-1 text-sm text-[var(--foreground)]">{result.tradeoffExplanation}</p>
            </div>

            <div className="grid gap-4 lg:grid-cols-3" data-testid="scenario-grid">
              {result.scenarios.map((scenario) => {
                const isRecommended = scenario.key === "C_balanced";
                return (
                  <article
                    key={scenario.key}
                    className={`rounded-xl border bg-white p-5 shadow-2xs ${
                      isRecommended
                        ? "border-[var(--civic-green-600)] ring-2 ring-[var(--civic-green-600)]/20"
                        : "border-[var(--civic-slate-200)]"
                    }`}
                  >
                    <h2 className="text-base font-bold text-[var(--foreground)]">
                      {scenario.label}
                    </h2>
                    <p className="mt-1 text-xs text-[var(--civic-slate-600)]">
                      {scenario.objectiveSummary}
                    </p>

                    <dl className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-[var(--civic-green-50)] p-3 text-xs">
                      <div>
                        <dt className="text-[var(--civic-slate-600)]">Total Cost</dt>
                        <dd className="font-bold text-[var(--foreground)]">
                          {formatLakhs(scenario.totalCostInr)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--civic-slate-600)]">Wards Covered</dt>
                        <dd className="font-bold text-[var(--foreground)]">
                          {scenario.wardsCovered}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--civic-slate-600)]">Avg Plan Score</dt>
                        <dd className="font-bold text-[var(--civic-green-700)]">
                          {scenario.averagePlanScore}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--civic-slate-600)]">Households Helped</dt>
                        <dd className="font-bold text-[var(--foreground)]">
                          {scenario.householdsHelped} (Sim.)
                        </dd>
                      </div>
                    </dl>

                    <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-[var(--civic-slate-600)]">
                      Selected Plans ({scenario.selectedPlans.length})
                    </h3>
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {scenario.selectedPlans.map((p) => (
                        <li
                          key={p.planId}
                          className="flex items-center justify-between rounded border border-[var(--civic-slate-200)] px-2.5 py-1.5"
                        >
                          <span className="font-medium text-[var(--foreground)]">
                            {p.wardId.toUpperCase()} · {p.title}
                          </span>
                          <span className="text-[var(--civic-slate-600)]">
                            {formatLakhs(p.costInr)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </article>
                );
              })}
            </div>
          </div>
        )}
      </AppShell>
    </RoleGuard>
  );
}
