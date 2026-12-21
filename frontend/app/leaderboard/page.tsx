"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { getApiClient } from "@/lib/api/client";
import type { LeaderboardEntry, LeaderboardSortKey, WardSummary } from "@/lib/api/types";

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

export default function LeaderboardPage() {
  const [wards, setWards] = useState<WardSummary[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<string>("ward-01");
  const [sortBy, setSortBy] = useState<LeaderboardSortKey>("score");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [loadedKey, setLoadedKey] = useState<string>("");

  const requestKey = `${selectedWardId}:${sortBy}`;
  const loading = loadedKey !== requestKey;

  useEffect(() => {
    getApiClient().listWards().then(setWards);
  }, []);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listLeaderboard(selectedWardId || undefined, sortBy)
      .then((list) => {
        if (!active) return;
        setEntries(list);
        setLoadedKey(`${selectedWardId}:${sortBy}`);
      });
    return () => {
      active = false;
    };
  }, [selectedWardId, sortBy]);

  function toggleCompare(planId: string) {
    setCompareIds((prev) =>
      prev.includes(planId)
        ? prev.filter((id) => id !== planId)
        : prev.length < 3
          ? [...prev, planId]
          : [...prev.slice(1), planId],
    );
  }

  const comparedEntries = entries.filter((e) => compareIds.includes(e.planId));

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "analyst", "youth_council"]}>
      <AppShell
        title="Ward Leaderboard"
        subtitle="Compare resident plans by transparent Plan Score, cost, and simulated outcomes."
      >
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-xs font-medium text-[var(--civic-slate-600)]">
              Ward
              <select
                aria-label="Filter by ward"
                value={selectedWardId}
                onChange={(e) => {
                  setSelectedWardId(e.target.value);
                  setCompareIds([]);
                }}
                className="ml-2 rounded-lg border border-[var(--civic-slate-200)] bg-white px-2.5 py-1.5 text-sm text-[var(--foreground)]"
              >
                <option value="">All Wards</option>
                {wards.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[var(--civic-slate-600)]">
              Sort by
              <select
                aria-label="Sort leaderboard"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as LeaderboardSortKey)}
                className="ml-2 rounded-lg border border-[var(--civic-slate-200)] bg-white px-2.5 py-1.5 text-sm text-[var(--foreground)]"
              >
                <option value="score">Plan Score (Highest)</option>
                <option value="cost">Cost (Lowest)</option>
                <option value="support">Community Support (Highest)</option>
              </select>
            </label>
          </div>

          <span className="text-xs text-[var(--civic-slate-600)]">
            Select up to 3 plans to compare side by side
          </span>
        </div>

        {loading ? (
          <p className="mt-6 text-sm text-[var(--civic-slate-600)]">Loading leaderboard...</p>
        ) : entries.length === 0 ? (
          <p className="mt-6 text-sm text-[var(--civic-slate-600)]">
            No submitted plans for this ward yet.
          </p>
        ) : (
          <div className="mt-5 space-y-3" data-testid="leaderboard-list">
            {entries.map((entry, idx) => {
              const isCompared = compareIds.includes(entry.planId);
              return (
                <article
                  key={entry.planId}
                  className="civic-card flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4 shadow-2xs"
                >
                  <div className="flex items-start gap-4">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--civic-green-100)] text-sm font-bold text-[var(--civic-green-800)]">
                      #{idx + 1}
                    </span>
                    <div>
                      <h2 className="text-base font-semibold text-[var(--foreground)]">
                        {entry.title}
                      </h2>
                      <p className="text-xs text-[var(--civic-slate-600)]">
                        By {entry.authorName} · {entry.placements.length} interventions ·{" "}
                        {formatLakhs(entry.totalCostInr)} ({entry.budgetPool})
                      </p>
                      <p className="mt-1 text-xs text-[var(--civic-slate-600)]">
                        Flooded households: {entry.indicators.householdsFloodedBefore} →{" "}
                        <strong>{entry.indicators.householdsFloodedAfter}</strong> (Simulated Estimate)
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4">
                    <div className="text-right">
                      <p className="text-xs text-[var(--civic-slate-600)]">Plan Score</p>
                      <p className="text-xl font-bold text-[var(--civic-green-700)]">
                        {entry.scoreCard.totalScore}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-[var(--civic-slate-600)]">Support</p>
                      <p className="text-sm font-semibold text-[var(--foreground)]">
                        {entry.supportVotes} votes
                      </p>
                    </div>

                    <label className="flex items-center gap-1.5 rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-medium cursor-pointer hover:bg-[var(--civic-green-50)]">
                      <input
                        type="checkbox"
                        checked={isCompared}
                        onChange={() => toggleCompare(entry.planId)}
                      />
                      <span>Compare</span>
                    </label>

                    <Link
                      href={`/plans/${entry.planId}`}
                      className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-semibold text-[var(--civic-green-700)] hover:bg-[var(--civic-green-50)]"
                    >
                      Endorse &amp; Discuss
                    </Link>

                    <Link
                      href={`/builder?wardId=${entry.wardId}&forkPlanId=${entry.planId}`}
                      className="civic-press rounded-lg bg-[var(--civic-green-600)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)]"
                    >
                      Fork Plan
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {comparedEntries.length >= 2 && (
          <section
            aria-label="Side-by-side plan comparison"
            className="mt-6 rounded-xl border border-[var(--civic-green-600)] bg-white p-5 shadow-sm"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[var(--foreground)]">
                Side-by-Side Comparison
              </h2>
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                Simulated Estimate
              </span>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--civic-slate-200)] text-xs text-[var(--civic-slate-600)]">
                    <th className="py-2 pr-4">Metric</th>
                    {comparedEntries.map((e) => (
                      <th key={e.planId} className="py-2 pr-4 font-semibold text-[var(--foreground)]">
                        {e.title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--civic-slate-200)] text-xs">
                  <tr>
                    <td className="py-2 pr-4 font-medium">Total Plan Score</td>
                    {comparedEntries.map((e) => (
                      <td key={e.planId} className="py-2 pr-4 font-bold text-[var(--civic-green-700)]">
                        {e.scoreCard.totalScore} / 100
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-medium">Cost</td>
                    {comparedEntries.map((e) => (
                      <td key={e.planId} className="py-2 pr-4">
                        {formatLakhs(e.totalCostInr)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-medium">Community Support</td>
                    {comparedEntries.map((e) => (
                      <td key={e.planId} className="py-2 pr-4">
                        {e.supportVotes} votes
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-medium">Flooded Households (After)</td>
                    {comparedEntries.map((e) => (
                      <td key={e.planId} className="py-2 pr-4">
                        {e.indicators.householdsFloodedAfter} (from{" "}
                        {e.indicators.householdsFloodedBefore})
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-medium">Water Shortage Days (After)</td>
                    {comparedEntries.map((e) => (
                      <td key={e.planId} className="py-2 pr-4">
                        {e.indicators.waterShortageDaysAfter}d
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        )}
      </AppShell>
    </RoleGuard>
  );
}
