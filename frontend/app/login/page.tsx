"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ApiClientError } from "@/lib/api/client";
import type { UserRole } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { resolveApiConfig } from "@/lib/api/client";
import { getHomeRouteForRole, ROLE_LABELS } from "@/lib/auth/roles";

const DEMO_ROLES: { role: UserRole; email: string }[] = [
  { role: "resident", email: "resident@wardwise.local" },
  { role: "municipal", email: "municipal@wardwise.local" },
  { role: "analyst", email: "analyst@wardwise.local" },
  { role: "youth_council", email: "youth@wardwise.local" },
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
    setSubmitting(true);
    try {
      const session = await login({ email: demoEmail, password: "demo1234" });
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

  return (
    <main className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-[var(--civic-slate-200)] bg-white p-6 shadow-sm">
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

        {isMock && <div className="mt-6 border-t border-[var(--civic-slate-200)] pt-4">
          <p className="text-xs font-medium uppercase tracking-wide text-[var(--civic-slate-600)]">
            Quick demo sign-in (synthetic)
          </p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {DEMO_ROLES.map((item) => (
              <button
                key={item.role}
                type="button"
                disabled={submitting}
                onClick={() => handleDemoSignIn(item.role, item.email)}
                className="rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-left text-xs font-medium text-[var(--foreground)] hover:bg-[var(--civic-green-50)]"
              >
                {ROLE_LABELS[item.role]}
              </button>
            ))}
          </div>
        </div>}
      </div>
    </main>
  );
}
