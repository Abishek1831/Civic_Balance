"use client";

import { X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { StormTestPanel } from "@/components/simulation/StormTestPanel";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type {
  CouncilRecommendation,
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

  const [councilRecs, setCouncilRecs] = useState<CouncilRecommendation[]>([]);
  const [councilDrafts, setCouncilDrafts] = useState<Record<string, string>>({});
  const [councilError, setCouncilError] = useState<string | null>(null);

  useEffect(() => {
    getApiClient().listWards().then(setWards);
    getApiClient().listCouncilRecommendations().then(setCouncilRecs);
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

  async function handleCouncilRespond(recId: string) {
    setCouncilError(null);
    const text = councilDrafts[recId] ?? "";
    try {
      const updated = await getApiClient().respondToCouncilRecommendation(recId, text);
      setCouncilRecs((prev) => prev.map((r) => (r.id === recId ? updated : r)));
    } catch (err) {
      setCouncilError(err instanceof ApiClientError ? err.message : "Failed to record response.");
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
                className="civic-card flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4 shadow-2xs"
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

        {/* Youth Council Recommendations (Mandatory Response Rule) */}
        <section
          aria-label="Youth Council Recommendations"
          className="mt-8 rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-3"
          data-testid="municipal-council-section"
        >
          <h2 className="text-base font-bold text-[var(--foreground)]">
            Youth &amp; Future Generations Council Recommendations
          </h2>
          <p className="text-xs text-[var(--civic-slate-600)]">
            Municipal officers must record a public response to every council recommendation.
          </p>
          {councilError && (
            <p role="alert" className="text-xs text-red-700">
              {councilError}
            </p>
          )}
          <div className="space-y-3">
            {councilRecs.map((rec) => (
              <div
                key={rec.id}
                className="rounded-lg border border-[var(--civic-slate-200)] p-3 text-xs space-y-2"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[var(--civic-green-700)]">
                    {rec.wardId.toUpperCase()} · {rec.planTitle}
                  </span>
                  <span className="text-[var(--civic-slate-600)]">By {rec.submittedBy}</span>
                </div>
                <p className="text-sm font-semibold text-[var(--foreground)]">{rec.recommendation}</p>
                {rec.municipalResponse ? (
                  <p className="rounded bg-[var(--civic-green-50)] p-2 text-[var(--civic-green-800)]">
                    ✓ Recorded response: {rec.municipalResponse}
                  </p>
                ) : (
                  <div className="flex gap-2">
                    <input
                      aria-label={`Response for ${rec.planTitle}`}
                      value={councilDrafts[rec.id] ?? ""}
                      onChange={(e) =>
                        setCouncilDrafts((prev) => ({ ...prev, [rec.id]: e.target.value }))
                      }
                      placeholder="Write mandatory on-record response..."
                      className="flex-1 rounded border border-[var(--civic-slate-200)] px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => handleCouncilRespond(rec.id)}
                      className="rounded bg-[var(--civic-green-600)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)]"
                    >
                      Record Response
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        {pendingDecision && (
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Record Municipal Decision"
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          >
            <div className="civic-dialog-enter w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-lg font-bold capitalize text-[var(--foreground)]">
                  {pendingDecision.action} Plan
                </h2>
                <button
                  type="button"
                  aria-label="Cancel"
                  title="Cancel"
                  onClick={() => setPendingDecision(null)}
                  className="civic-press rounded-lg border border-[var(--civic-slate-200)] p-1.5 text-[var(--civic-slate-600)] hover:bg-[var(--civic-green-50)]"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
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
                  disabled={submittingDecision}
                  onClick={handleConfirmDecision}
                  className="civic-press rounded-lg bg-[var(--civic-green-600)] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-50"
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
