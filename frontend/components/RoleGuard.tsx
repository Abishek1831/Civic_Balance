"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import type { UserRole } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { getHomeRouteForRole, ROLE_LABELS } from "@/lib/auth/roles";

interface RoleGuardProps {
  allowedRoles: UserRole[];
  children: ReactNode;
}

export function RoleGuard({ allowedRoles, children }: RoleGuardProps) {
  const { user, isHydrated } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isHydrated && !user) {
      router.replace("/login");
    }
  }, [isHydrated, user, router]);

  if (!isHydrated || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6">
        <p className="text-sm text-[var(--civic-slate-600)]">Checking session...</p>
      </div>
    );
  }

  if (!allowedRoles.includes(user.role)) {
    const homeRoute = getHomeRouteForRole(user.role);
    return (
      <main className="min-h-screen flex items-center justify-center p-6">
        <section
          role="alert"
          className="max-w-md w-full rounded-xl border border-red-200 bg-white p-6 shadow-sm"
        >
          <p className="text-xs font-semibold uppercase tracking-wide text-[var(--civic-red-700)]">
            403 · Access Restricted
          </p>
          <h1 className="mt-2 text-xl font-semibold text-[var(--foreground)]">
            You do not have permission to view this page
          </h1>
          <p className="mt-2 text-sm text-[var(--civic-slate-600)]">
            Signed in as <strong>{ROLE_LABELS[user.role]}</strong>. This workspace requires{" "}
            {allowedRoles.map((r) => ROLE_LABELS[r]).join(" or ")} access.
          </p>
          <Link
            href={homeRoute}
            className="mt-5 inline-flex items-center justify-center rounded-lg bg-[var(--civic-green-600)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--civic-green-700)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--civic-green-700)]"
          >
            Go to my {ROLE_LABELS[user.role]} home
          </Link>
        </section>
      </main>
    );
  }

  return <>{children}</>;
}
