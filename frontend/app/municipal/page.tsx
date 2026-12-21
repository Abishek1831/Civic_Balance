"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { StormTestPanel } from "@/components/simulation/StormTestPanel";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type {
  DecisionAction,
  LeaderboardEntry,
  ScoreCard,
  SimResult,
  WardSummary,
  WardTwinGrid,
} from "@/lib/api/types";

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

const STATUS_BADGE: Record<string, string> = {
  submitted: "bg-slate-100 text-slate-700",
  approved: "bg-emerald-100 text-emerald-800",
  deferred: "bg-amber-100 text-amber-800",
  rejected: "bg-red-100 text-red-800",
};

export default function MunicipalHomePage() {
  const [wards, setWards] = useState<WardSummary[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<string>("");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [loadedWardKey, setLoadedWardKey] = useState<string>("__init__");

  const [inspectGrid, setInspectGrid] = useState<WardTwinGrid | null>(null);
  const [inspectSim, setInspectSim] = useState<SimResult | null>(null);
  const [inspectScore, setInspectScore] = useState<ScoreCard | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [inspectOpen, setInspectOpen] = useState(false);

  const [pendingDecision, setPendingDecision] = useState<{
    entry: LeaderboardEntry;
    action: DecisionAction;
  } | null>(null);
  const [reason, setReason] = useState("");
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const [submittingDecision, setSubmittingDecision] = useState(false);

  useEffect(() => {
    getApiClient().listWards().then(setWards);
  }, []);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listLeaderboard(selectedWardId || undefined, "score")
      .then((list) => {
        if (!active) return;
        setEntries(list);
        setLoadedWardKey(selectedWardId);
      });
    return () => {
      active = false;
    };
  }, [selectedWardId]);

  const loading = loadedWardKey !== selectedWardId;

  async function handleInspect(entry: LeaderboardEntry) {
    setInspectOpen(true);
    setInspectLoading(true);
    setInspectError(null);
    try {
      const api = getApiClient();
      const planInput = {
        wardId: entry.wardId,
        title: entry.title,
        budgetPool: entry.budgetPool,
        placements: entry.placements,
      };
      const [grid, sim] = await Promise.all([
        api.getWardTwin(entry.wardId),
        api.simulatePlan(entry.planId, planInput),
      ]);
      setInspectGrid(grid);
      setInspectSim(sim);
      setInspectScore(entry.scoreCard);
    } catch (err) {
      setInspectError(err instanceof ApiClientError ? err.message : "Failed to load evidence.");
    } finally {
      setInspectLoading(false);
    }
  }

  async function handleConfirmDecision() {
    if (!pendingDecision) return;
    if (!reason.trim()) {
      setDecisionError("A written reason is mandatory for every municipal decision.");
      return;
    }
    setSubmittingDecision(true);
    setDecisionError(null);
    try {
      await getApiClient().submitDecision(
        pendingDecision.entry.planId,
        pendingDecision.action,
        reason,
      );
      const refreshed = await getApiClient().listLeaderboard(selectedWardId || undefined, "score");
      setEntries(refreshed);
      setPendingDecision(null);
      setReason("");
    } catch (err) {
      setDecisionError(err instanceof ApiClientError ? err.message : "Decision failed.");
    } finally {
      setSubmittingDecision(false);
    }
  }

  return (
    <RoleGuard allowedRoles={["municipal"]}>
      <AppShell
        title="Municipal Approval Console"
        subtitle="Review ranked plans with simulation evidence and record decisions with mandatory written reasons."
      >
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
          <label className="text-xs font-medium text-[var(--civic-slate-600)]">
            Ward scope
            <select
              aria-label="Filter plans by ward"
              value={selectedWardId}
              onChange={(e) => setSelectedWardId(e.target.value)}
              className="ml-2 rounded-lg border border-[var(--civic-slate-200)] bg-white px-2.5 py-1.5 text-sm text-[var(--foreground)]"
            >
              <option value="">Citywide (All Wards)</option>
              {wards.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </label>

          <Link
            href="/decisions"
            className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-semibold text-[var(--civic-green-700)] hover:bg-[var(--civic-green-50)]"
          >
            View Public Decision Log →
          </Link>
        </div>

        {loading ? (
          <p className="mt-6 text-sm text-[var(--civic-slate-600)]">Loading ranked plans...</p>
        ) : (
          <div className="mt-5 space-y-3" data-testid="municipal-plan-list">
            {entries.map((entry, idx) => (
              <article
                key={entry.planId}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4 shadow-2xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-[var(--civic-green-100)] px-2 py-0.5 text-xs font-bold text-[var(--civic-green-800)]">
                      #{idx + 1} · {entry.wardId.toUpperCase()}
                    </span>
                    <h2 className="text-base font-semibold text-[var(--foreground)]">
                      {entry.title}
                    </h2>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        STATUS_BADGE[entry.status] ?? "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {entry.status}
                    </span>
                  </div>
                  <p className="text-xs text-[var(--civic-slate-600)]">
                    Cost: {formatLakhs(entry.totalCostInr)} ({entry.budgetPool}) · Plan Score:{" "}
                    <strong>{entry.scoreCard.totalScore}</strong> · Support: {entry.supportVotes}{" "}
                    votes · Flooded: {entry.indicators.householdsFloodedBefore} →{" "}
                    {entry.indicators.householdsFloodedAfter} (Simulated Estimate)
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleInspect(entry)}
                    className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--civic-green-50)]"
                  >
                    Inspect Evidence
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPendingDecision({ entry, action: "approved" });
                      setReason("");
                      setDecisionError(null);
                    }}
                    className="rounded-lg bg-[var(--civic-green-600)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)]"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPendingDecision({ entry, action: "deferred" });
                      setReason("");
                      setDecisionError(null);
                    }}
                    className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                  >
                    Defer
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPendingDecision({ entry, action: "rejected" });
                      setReason("");
                      setDecisionError(null);
                    }}
                    className="rounded-lg border border-red-300 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
                  >
                    Reject
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}

        {pendingDecision && (
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Record Municipal Decision"
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          >
            <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
              <h2 className="text-lg font-bold capitalize text-[var(--foreground)]">
                {pendingDecision.action} Plan
              </h2>
              <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
                {pendingDecision.entry.title} (Score {pendingDecision.entry.scoreCard.totalScore})
              </p>

              <label
                htmlFor="decision-reason"
                className="mt-4 block text-xs font-semibold uppercase tracking-wide text-[var(--civic-slate-600)]"
              >
                Written reason (mandatory)
              </label>
              <textarea
                id="decision-reason"
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain how this decision aligns with simulation evidence and ward need..."
                className="mt-1.5 w-full rounded-lg border border-[var(--civic-slate-200)] p-2.5 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
              />

              {decisionError && (
                <p role="alert" className="mt-2 rounded bg-red-50 px-3 py-1.5 text-xs text-red-700">
                  {decisionError}
                </p>
              )}

              <div className="mt-5 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setPendingDecision(null)}
                  className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={submittingDecision}
                  onClick={handleConfirmDecision}
                  className="rounded-lg bg-[var(--civic-green-600)] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-50"
                >
                  {submittingDecision ? "Recording..." : "Confirm Decision"}
                </button>
              </div>
            </div>
          </div>
        )}

        {inspectOpen && inspectGrid && (
          <StormTestPanel
            grid={inspectGrid}
            simResult={inspectSim}
            scoreCard={inspectScore}
            loading={inspectLoading}
            error={inspectError}
            onClose={() => setInspectOpen(false)}
          />
        )}
      </AppShell>
    </RoleGuard>
  );
}
