"use client";

import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";

export default function AnalystHomePage() {
  return (
    <RoleGuard allowedRoles={["analyst", "municipal"]}>
      <AppShell
        title="Policy & GIS Analyst Workspace"
        subtitle="Inspect WARDWISE scenarios, what-if budgets, and geographic fairness metrics."
      >
        <div className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-6">
          <h2 className="text-base font-semibold text-[var(--foreground)]">
            Analyst Workspace Ready
          </h2>
          <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
            Scenario A/B/C optimization, what-if budget controls, and fairness audit overlays will
            appear here.
          </p>
        </div>
      </AppShell>
    </RoleGuard>
  );
}
