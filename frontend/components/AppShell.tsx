"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { getApiClient } from "@/lib/api/client";
import type { AppNotification } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { ROLE_LABELS, ROLE_NAV_ITEMS } from "@/lib/auth/roles";
import { useI18n } from "@/lib/i18n/I18nContext";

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
  const { lang, setLang, t } = useI18n();
  const pathname = usePathname();
  const router = useRouter();
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [bellOpen, setBellOpen] = useState(false);

  useEffect(() => {
    if (!user) return;
    let active = true;
    getApiClient()
      .listNotifications()
      .then((list) => {
        if (active) setNotifications(list);
      });
    return () => {
      active = false;
    };
  }, [user]);

  const unreadCount = notifications.filter((n) => !n.read).length;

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
            <div className="relative flex items-center gap-3">
              <div className="flex rounded-lg border border-[var(--civic-slate-200)] p-0.5 text-xs">
                <button
                  type="button"
                  aria-pressed={lang === "en"}
                  onClick={() => setLang("en")}
                  className={`rounded px-2 py-1 font-semibold ${
                    lang === "en"
                      ? "bg-[var(--civic-green-600)] text-white"
                      : "text-[var(--civic-slate-600)]"
                  }`}
                >
                  EN
                </button>
                <button
                  type="button"
                  aria-pressed={lang === "ta"}
                  onClick={() => setLang("ta")}
                  className={`rounded px-2 py-1 font-semibold ${
                    lang === "ta"
                      ? "bg-[var(--civic-green-600)] text-white"
                      : "text-[var(--civic-slate-600)]"
                  }`}
                >
                  தமிழ்
                </button>
              </div>
              <button
                type="button"
                aria-label={`Notifications (${unreadCount} unread)`}
                onClick={() => setBellOpen((o) => !o)}
                className="relative rounded-lg border border-[var(--civic-slate-200)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--civic-green-50)]"
              >
                🔔 {unreadCount > 0 && <span className="ml-1 font-bold text-[var(--civic-green-700)]">{unreadCount}</span>}
              </button>

              {bellOpen && (
                <div
                  role="region"
                  aria-label="Notifications"
                  className="absolute right-0 top-11 z-50 w-80 rounded-xl border border-[var(--civic-slate-200)] bg-white p-3 shadow-xl"
                >
                  <div className="flex items-center justify-between border-b border-[var(--civic-slate-200)] pb-2">
                    <span className="text-xs font-bold text-[var(--foreground)]">
                      Notifications
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        getApiClient().markAllNotificationsRead().then(setNotifications)
                      }
                      className="text-[11px] font-medium text-[var(--civic-green-700)] hover:underline"
                    >
                      Mark all read
                    </button>
                  </div>
                  <ul className="mt-2 max-h-60 space-y-2 overflow-y-auto text-xs">
                    {notifications.map((n) => (
                      <li
                        key={n.id}
                        className={`rounded-lg p-2 ${
                          n.read ? "bg-slate-50" : "bg-[var(--civic-green-50)]"
                        }`}
                      >
                        <p className="font-semibold text-[var(--foreground)]">{n.title}</p>
                        <p className="mt-0.5 text-[var(--civic-slate-600)]">{n.body}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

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
                {t("signOut")}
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
