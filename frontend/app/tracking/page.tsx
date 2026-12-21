"use client";

import { Download, Printer } from "lucide-react";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { getApiClient } from "@/lib/api/client";
import type { TrackedProject } from "@/lib/api/types";

function formatLakhs(inr: number): string {
  return `Rs ${(inr / 100000).toFixed(2)} L`;
}

export default function ProjectTrackingPage() {
  const [projects, setProjects] = useState<TrackedProject[]>([]);
  const [csvExported, setCsvExported] = useState(false);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listTrackedProjects()
      .then((list) => {
        if (active) setProjects(list);
      });
    return () => {
      active = false;
    };
  }, []);

  function handleExportCsv() {
    const header = "ProjectID,Ward,Title,Status,PlannedSpendINR,ActualSpendINR,EstimatedOutcome,PlannedOutcome,VerifiedOutcome";
    const rows = projects.map(
      (p) =>
        `"${p.id}","${p.wardId}","${p.title}","${p.status}",${p.plannedSpendInr},${p.actualSpendInr},"${p.outcomes.estimated}","${p.outcomes.planned}","${p.outcomes.verified}"`,
    );
    const csv = [header, ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "civic-balance-tracking-report.csv";
    link.click();
    URL.revokeObjectURL(url);
    setCsvExported(true);
  }

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "analyst", "youth_council"]}>
      <AppShell
        title="Project Implementation Tracking"
        subtitle="Track milestones, planned vs actual spend, and strictly separated estimated, planned, and verified outcomes."
      >
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--civic-slate-200)] bg-white p-4">
          <p className="text-xs text-[var(--civic-slate-600)]">
            Projected simulation estimates are never shown as verified field outcomes.
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleExportCsv}
              className="civic-press inline-flex items-center gap-1.5 rounded-lg bg-[var(--civic-green-600)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)]"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Export CSV Report</span>
            </button>
            <button
              type="button"
              aria-label="Print or export PDF"
              title="Print / PDF"
              onClick={() => window.print()}
              className="civic-press inline-flex items-center gap-1.5 rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--civic-green-50)]"
            >
              <Printer className="h-3.5 w-3.5" aria-hidden="true" />
              <span>PDF</span>
            </button>
          </div>
        </div>

        {csvExported && (
          <p className="mb-4 text-xs font-medium text-[var(--civic-green-700)]">
            ✓ CSV report downloaded.
          </p>
        )}

        <div className="space-y-5" data-testid="tracking-project-list">
          {projects.map((project) => (
            <article
              key={project.id}
              className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span className="text-xs font-bold text-[var(--civic-green-700)]">
                    {project.wardId.toUpperCase()}
                  </span>
                  <h2 className="text-lg font-bold text-[var(--foreground)]">{project.title}</h2>
                </div>
                <div className="text-right text-xs">
                  <p>
                    Planned Spend: <strong>{formatLakhs(project.plannedSpendInr)}</strong>
                  </p>
                  <p>
                    Actual Spend: <strong>{formatLakhs(project.actualSpendInr)}</strong>
                  </p>
                </div>
              </div>

              {/* Strictly separated outcome labels */}
              <div className="grid gap-3 md:grid-cols-3">
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs">
                  <span className="rounded bg-amber-200 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-900">
                    Estimated
                  </span>
                  <p className="mt-1.5 text-[var(--foreground)]">{project.outcomes.estimated}</p>
                </div>
                <div className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs">
                  <span className="rounded bg-sky-200 px-2 py-0.5 text-[10px] font-bold uppercase text-sky-900">
                    Planned
                  </span>
                  <p className="mt-1.5 text-[var(--foreground)]">{project.outcomes.planned}</p>
                </div>
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs">
                  <span className="rounded bg-emerald-200 px-2 py-0.5 text-[10px] font-bold uppercase text-emerald-900">
                    Verified
                  </span>
                  <p className="mt-1.5 text-[var(--foreground)]">{project.outcomes.verified}</p>
                </div>
              </div>

              {/* Milestones */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--civic-slate-600)]">
                  Milestones
                </h3>
                <ul className="mt-2 space-y-1.5 text-xs">
                  {project.milestones.map((m) => (
                    <li
                      key={m.id}
                      className="flex items-center justify-between rounded border border-[var(--civic-slate-200)] px-3 py-2"
                    >
                      <span>{m.title}</span>
                      <span className="capitalize text-[var(--civic-slate-600)]">
                        {m.status.replace("_", " ")} · {m.targetDate}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>
      </AppShell>
    </RoleGuard>
  );
}
