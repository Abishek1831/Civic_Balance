"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type { CouncilRecommendation, LeaderboardEntry } from "@/lib/api/types";

export default function YouthCouncilHomePage() {
  const [plans, setPlans] = useState<LeaderboardEntry[]>([]);
  const [recommendations, setRecommendations] = useState<CouncilRecommendation[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState("plan-w01-drainage");
  const [recommendation, setRecommendation] = useState("");
  const [climateLensNotes, setClimateLensNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const api = getApiClient();
    Promise.all([api.listLeaderboard(undefined, "score"), api.listCouncilRecommendations()]).then(
      ([planList, recList]) => {
        if (!active) return;
        setPlans(planList);
        setRecommendations(recList);
        if (planList.length > 0) setSelectedPlanId(planList[0].planId);
      },
    );
    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await getApiClient().submitCouncilRecommendation(
        selectedPlanId,
        recommendation,
        climateLensNotes,
      );
      setRecommendations((prev) => [created, ...prev]);
      setRecommendation("");
      setClimateLensNotes("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to submit recommendation.");
    }
  }

  return (
    <RoleGuard allowedRoles={["youth_council", "municipal"]}>
      <AppShell
        title="Youth & Future Generations Council"
        subtitle="Review shortlisted plans through a long-term climate lens. The municipality must respond on record."
      >
        <div className="grid gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleSubmit}
            className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-4 h-fit"
          >
            <h2 className="text-base font-bold text-[var(--foreground)]">
              Submit Climate Recommendation
            </h2>

            <div>
              <label htmlFor="council-plan" className="block text-xs font-medium text-[var(--civic-slate-600)]">
                Shortlisted Plan
              </label>
              <select
                id="council-plan"
                value={selectedPlanId}
                onChange={(e) => setSelectedPlanId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] bg-white px-3 py-2 text-sm"
              >
                {plans.map((p) => (
                  <option key={p.planId} value={p.planId}>
                    {p.wardId.toUpperCase()} · {p.title} (Score {p.scoreCard.totalScore})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="council-rec" className="block text-xs font-medium text-[var(--civic-slate-600)]">
                Recommendation Summary
              </label>
              <input
                id="council-rec"
                value={recommendation}
                onChange={(e) => setRecommendation(e.target.value)}
                placeholder="e.g., Prioritize permeable bio-swales for 2050 storm resilience"
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="council-notes" className="block text-xs font-medium text-[var(--civic-slate-600)]">
                Long-Term Climate Lens Notes
              </label>
              <textarea
                id="council-notes"
                rows={3}
                value={climateLensNotes}
                onChange={(e) => setClimateLensNotes(e.target.value)}
                placeholder="Explain intergenerational impact, groundwater recharge, and heat resilience..."
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] p-2.5 text-sm"
              />
            </div>

            {error && (
              <p role="alert" className="text-xs text-red-700">
                {error}
              </p>
            )}

            <button
              type="submit"
              className="w-full rounded-lg bg-[var(--civic-green-600)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--civic-green-700)]"
            >
              Submit Recommendation
            </button>
          </form>

          <section className="space-y-3" data-testid="council-recommendation-list">
            <h2 className="text-base font-bold text-[var(--foreground)]">
              Submitted Recommendations ({recommendations.length})
            </h2>
            {recommendations.map((rec) => (
              <article
                key={rec.id}
                className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-4 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-[var(--civic-green-700)]">
                    {rec.wardId.toUpperCase()} · {rec.planTitle}
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      rec.municipalResponse
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {rec.municipalResponse ? "Responded on Record" : "Awaiting Municipal Response"}
                  </span>
                </div>
                <p className="text-sm font-semibold text-[var(--foreground)]">{rec.recommendation}</p>
                <p className="text-xs text-[var(--civic-slate-600)]">{rec.climateLensNotes}</p>
                {rec.municipalResponse && (
                  <div className="rounded-lg bg-[var(--civic-green-50)] p-2.5 text-xs">
                    <p className="font-semibold text-[var(--civic-green-800)]">
                      Municipal Response ({rec.respondedBy}):
                    </p>
                    <p className="mt-0.5 text-[var(--foreground)]">{rec.municipalResponse}</p>
                  </div>
                )}
              </article>
            ))}
          </section>
        </div>
      </AppShell>
    </RoleGuard>
  );
}
