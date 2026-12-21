"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { useAuth } from "@/lib/auth/AuthContext";
import { ROLE_LABELS, ROLE_NAV_ITEMS } from "@/lib/auth/roles";

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const navItems = user ? ROLE_NAV_ITEMS[user.role] : [];

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-[var(--civic-slate-200)] bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href={user ? ROLE_NAV_ITEMS[user.role][0].href : "/login"}
              className="text-lg font-bold tracking-tight text-[var(--civic-green-700)]"
            >
              CIVIC-BALANCE
            </Link>
            <span className="rounded-full bg-[var(--civic-green-100)] px-2.5 py-0.5 text-xs font-medium text-[var(--civic-green-800)]">
              WARDWISE · Synthetic Demo
            </span>
          </div>

          {user && (
            <nav aria-label="Primary" className="flex flex-wrap items-center gap-2">
              {navItems.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                      active
                        ? "bg-[var(--civic-green-600)] text-white"
                        : "text-[var(--civic-slate-600)] hover:bg-[var(--civic-green-50)] hover:text-[var(--civic-green-800)]"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          )}

          {user && (
            <div className="flex items-center gap-3">
              <div className="text-right">
                <p className="text-sm font-medium text-[var(--foreground)]">{user.name}</p>
                <p className="text-xs text-[var(--civic-slate-600)]">{ROLE_LABELS[user.role]}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  logout();
                  router.push("/login");
                }}
                className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-[var(--civic-green-50)]"
              >
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-bold text-[var(--foreground)]">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-[var(--civic-slate-600)]">{subtitle}</p>}
        </div>
        {children}
      </main>
    </div>
  );
}
