"use client";

import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";

export default function MunicipalHomePage() {
  return (
    <RoleGuard allowedRoles={["municipal"]}>
      <AppShell
        title="Municipal Approval Console"
        subtitle="Review ranked ward plans, inspect simulation evidence, and record funding decisions."
      >
        <div className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-6">
          <h2 className="text-base font-semibold text-[var(--foreground)]">
            Municipal Workspace Ready
          </h2>
          <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
            Ranked plan review, mandatory-reason approvals, and WARDWISE portfolio comparison will
            appear here as subsequent tickets land.
          </p>
        </div>
      </AppShell>
    </RoleGuard>
  );
}
