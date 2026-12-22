"use client";

import { Blobatar } from "@blobatar/react";
import "blobatar/motion.css";
import { Bell, LogOut } from "lucide-react";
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
  document.documentElement.lang = lang === "ta" ? "ta" : "en";
}, [lang]);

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
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href={user ? ROLE_NAV_ITEMS[user.role][0].href : "/login"}
              className="text-lg font-bold tracking-tight text-[var(--civic-green-700)]"
            >
              CIVIC-BALANCE
            </Link>
            <span className="hidden sm:inline-block rounded-full bg-[var(--civic-green-100)] px-2.5 py-0.5 text-xs font-medium text-[var(--civic-green-800)]">
              WARDWISE · Synthetic Demo
            </span>
          </div>

          {user && (
            <div className="relative ml-auto flex shrink-0 items-center gap-3">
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
                className="relative flex items-center rounded-lg border border-[var(--civic-slate-200)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--civic-green-50)]"
              >
                <Bell className="h-4 w-4 text-[var(--civic-slate-600)]" aria-hidden="true" />
                {unreadCount > 0 && <span className="ml-1 font-bold text-[var(--civic-green-700)]">{unreadCount}</span>}
              </button>

              {bellOpen && (
                <div
                  role="region"
                  aria-label="Notifications"
                  className="civic-dialog-enter absolute right-0 top-11 z-50 w-[calc(100vw-2rem)] max-w-xs rounded-xl border border-[var(--civic-slate-200)] bg-white p-3 shadow-xl sm:w-80"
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

              <div className="flex items-center gap-2">
                <Blobatar name={user.email || user.name} animate="hover" size={32} />
                <div className="hidden text-right sm:block">
                  <p className="text-sm font-medium text-[var(--foreground)]">{user.name}</p>
                  <p className="text-xs text-[var(--civic-slate-600)]">{ROLE_LABELS[user.role]}</p>
                </div>
              </div>
              <button
                type="button"
                aria-label={t("signOut")}
                title={t("signOut")}
                onClick={() => {
                  logout();
                  router.push("/login");
                }}
                className="civic-press inline-flex items-center justify-center rounded-lg border border-[var(--civic-slate-200)] p-2 text-[var(--civic-slate-600)] hover:bg-[var(--civic-green-50)] hover:text-[var(--foreground)]"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>

        {user && (
          <nav
            aria-label="Primary"
            className="mx-auto flex max-w-6xl items-center gap-6 overflow-x-auto px-4 sm:px-6"
          >
            {navItems.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`shrink-0 border-b-2 py-2.5 text-sm transition-colors ${
                    active
                      ? "border-[var(--civic-green-600)] font-semibold text-[var(--civic-green-800)]"
                      : "border-transparent font-medium text-[var(--civic-slate-600)] hover:border-[var(--civic-slate-200)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        )}
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        <div className="mb-6">
          <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">{title}</h1>
          {subtitle && (
            <p className="mt-1 max-w-[65ch] text-sm leading-relaxed text-[var(--civic-slate-600)]">
              {subtitle}
            </p>
          )}
        </div>
        {children}
      </main>
    </div>
  );
}
