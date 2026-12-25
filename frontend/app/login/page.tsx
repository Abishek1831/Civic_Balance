"use client";

import { Check, Copy, KeyRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ApiClientError, resolveApiConfig } from "@/lib/api/client";
import type { UserRole } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { getHomeRouteForRole, ROLE_LABELS } from "@/lib/auth/roles";

const DEMO_PASSWORD =
  process.env.NEXT_PUBLIC_DEMO_PASSWORD?.trim() || "WardwiseDemo!2026";

const DEMO_ROLES: { role: UserRole; email: string; hint: string }[] = [
  { role: "resident", email: "resident@wardwise.local", hint: "Build plans, vote & comment" },
  { role: "municipal", email: "municipal@wardwise.local", hint: "Approve/reject with reason" },
  { role: "analyst", email: "analyst@wardwise.local", hint: "OR-Tools optimizer & fairness" },
  { role: "youth_council", email: "youth@wardwise.local", hint: "Climate-lens reviews" },
];

export default function LoginPage() {
  const { login, register } = useAuth();
  const isMock = resolveApiConfig().mode === "mock";
  const router = useRouter();

  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("resident");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session =
        mode === "login"
          ? await login({ email, password })
          : await register({ name, email, password, role });
      router.push(getHomeRouteForRole(session.user.role));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDemoSignIn(_demoRole: UserRole, demoEmail: string) {
    setError(null);
    setEmail(demoEmail);
    setPassword(DEMO_PASSWORD);
    setMode("login");
    setSubmitting(true);
    try {
      const session = await login({ email: demoEmail, password: DEMO_PASSWORD });
      router.push(getHomeRouteForRole(session.user.role));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Make sure this demo account exists on the backend.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleFillCredentials(demoEmail: string) {
    setMode("login");
    setEmail(demoEmail);
    setPassword(DEMO_PASSWORD);
    setError(null);
  }

  async function handleCopy(key: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((curr) => (curr === key ? null : curr)), 1500);
    } catch {
      // Clipboard may be blocked in some contexts
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-lg rounded-2xl border border-[var(--civic-slate-200)] bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-lg font-bold text-[var(--civic-green-700)]">CIVIC-BALANCE</span>
          <span className="rounded-full bg-[var(--civic-green-100)] px-2.5 py-0.5 text-xs font-medium text-[var(--civic-green-800)]">
            WARDWISE
          </span>
        </div>
        <h1 className="mt-3 text-xl font-semibold text-[var(--foreground)]">
          {mode === "login" ? "Sign in to your ward" : "Create a civic account"}
        </h1>
        <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
          Co-design ward plans, run simulations, and track public decisions.
        </p>

        <div className="mt-5 grid grid-cols-2 rounded-lg bg-[var(--civic-green-50)] p-1">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-md py-1.5 text-sm font-medium ${
              mode === "login"
                ? "bg-white text-[var(--civic-green-800)] shadow-xs"
                : "text-[var(--civic-slate-600)]"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`rounded-md py-1.5 text-sm font-medium ${
              mode === "register"
                ? "bg-white text-[var(--civic-green-800)] shadow-xs"
                : "text-[var(--civic-slate-600)]"
            }`}
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="name" className="block text-sm font-medium text-[var(--foreground)]">
                Full name
              </label>
              <input
                id="name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Anitha K."
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
              />
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-sm font-medium text-[var(--foreground)]">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="resident@wardwise.local"
              className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className="block text-sm font-medium text-[var(--foreground)]"
            >
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
            />
          </div>

          {isMock && mode === "register" && (
            <div>
              <label htmlFor="role" className="block text-sm font-medium text-[var(--foreground)]">
                Role
              </label>
              <select
                id="role"
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] bg-white px-3 py-2 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
              >
                {(Object.keys(ROLE_LABELS) as UserRole[]).map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </option>
                ))}
              </select>
            </div>
          )}

          {error && (
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-[var(--civic-red-700)]">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-[var(--civic-green-600)] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-60"
          >
            {submitting ? "Signing in..." : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>

        <section
          aria-label="Demo accounts"
          className="mt-6 rounded-xl border border-[var(--civic-green-200)] bg-[var(--civic-green-50)]/60 p-4"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[var(--civic-green-800)]">
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Demo Accounts (Judges / Testing)</span>
            </div>
            <button
              type="button"
              onClick={() => handleCopy("pw", DEMO_PASSWORD)}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--civic-green-200)] bg-white px-2 py-0.5 text-[11px] font-medium text-[var(--civic-green-800)] hover:bg-[var(--civic-green-100)]"
            >
              {copiedKey === "pw" ? (
                <Check className="h-3 w-3" aria-hidden="true" />
              ) : (
                <Copy className="h-3 w-3" aria-hidden="true" />
              )}
              <span>{DEMO_PASSWORD}</span>
            </button>
          </div>

          <p className="mt-1.5 text-[11px] text-[var(--civic-slate-600)]">
            Shared password for all demo roles above. Click any role to sign in immediately, or use Fill to populate the form.
          </p>

          <div className="mt-3 space-y-2">
            {DEMO_ROLES.map((item) => (
              <div
                key={item.role}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--civic-slate-200)] bg-white px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-[var(--foreground)]">
                    {ROLE_LABELS[item.role]}
                  </p>
                  <div className="flex items-center gap-1.5 text-[11px] text-[var(--civic-slate-600)]">
                    <code className="truncate font-mono">{item.email}</code>
                    <button
                      type="button"
                      aria-label={`Copy ${item.email}`}
                      onClick={() => handleCopy(item.email, item.email)}
                      className="text-[var(--civic-slate-500)] hover:text-[var(--civic-green-700)]"
                    >
                      {copiedKey === item.email ? (
                        <Check className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <Copy className="h-3 w-3" aria-hidden="true" />
                      )}
                    </button>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => handleFillCredentials(item.email)}
                    className="rounded-md border border-[var(--civic-slate-200)] px-2.5 py-1 text-[11px] font-medium text-[var(--civic-slate-700)] hover:bg-[var(--civic-slate-100)]"
                  >
                    Fill
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => handleDemoSignIn(item.role, item.email)}
                    className="rounded-md bg-[var(--civic-green-600)] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-60"
                  >
                    {ROLE_LABELS[item.role]}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}
