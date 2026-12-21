"use client";

import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";

export default function YouthCouncilHomePage() {
  return (
    <RoleGuard allowedRoles={["youth_council", "municipal"]}>
      <AppShell
        title="Youth & Future Generations Council"
        subtitle="Evaluate shortlisted plans through a long-term climate lens and submit formal recommendations."
      >
        <div className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-6">
          <h2 className="text-base font-semibold text-[var(--foreground)]">
            Council Review Workspace Ready
          </h2>
          <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
            Shortlisted plan reviews and mandatory municipal response tracking will appear here.
          </p>
        </div>
      </AppShell>
    </RoleGuard>
  );
}
