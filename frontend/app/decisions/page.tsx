"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { getApiClient } from "@/lib/api/client";
import type { DecisionLogEntry } from "@/lib/api/types";

const ACTION_BADGE: Record<string, string> = {
  approved: "bg-emerald-100 text-emerald-800",
  deferred: "bg-amber-100 text-amber-800",
  rejected: "bg-red-100 text-red-800",
};

export default function DecisionLogPage() {
  const [entries, setEntries] = useState<DecisionLogEntry[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listDecisionLog()
      .then((list) => {
        if (!active) return;
        setEntries(list);
        setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "analyst", "youth_council"]}>
      <AppShell
        title="Public Decision Log"
        subtitle="Append-only record of every municipal approval, deferral, and rejection with written reasons."
      >
        {!loaded ? (
          <p className="text-sm text-[var(--civic-slate-600)]">Loading decision log...</p>
        ) : entries.length === 0 ? (
          <p className="text-sm text-[var(--civic-slate-600)]">No decisions recorded yet.</p>
        ) : (
          <div className="space-y-3" data-testid="decision-log-list">
            {entries.map((entry) => (
              <article
                key={entry.id}
                className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-4 shadow-2xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        ACTION_BADGE[entry.action] ?? "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {entry.action}
                    </span>
                    <h2 className="text-base font-semibold text-[var(--foreground)]">
                      {entry.planTitle}
                    </h2>
                    <span className="text-xs text-[var(--civic-slate-600)]">
                      ({entry.wardId.toUpperCase()})
                    </span>
                  </div>
                  <span className="text-xs font-semibold text-[var(--civic-green-700)]">
                    Plan Score: {entry.planScore}
                  </span>
                </div>

                <p className="mt-2 text-sm text-[var(--foreground)]">{entry.reason}</p>
                <p className="mt-2 text-xs text-[var(--civic-slate-600)]">
                  Recorded by {entry.officerName} · {new Date(entry.createdAt).toLocaleString()}
                </p>
              </article>
            ))}
          </div>
        )}
      </AppShell>
    </RoleGuard>
  );
}
