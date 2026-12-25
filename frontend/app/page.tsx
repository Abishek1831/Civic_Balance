"use client";

import { ArrowDown, ArrowRight, Compass, Layers, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ResidentCrowdIllustration } from "@/components/landing/ResidentCrowdIllustration";
import { getApiClient, resolveApiConfig } from "@/lib/api/client";
import type { WardSummary } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { getHomeRouteForRole } from "@/lib/auth/roles";

export default function LandingPage() {
  const { user } = useAuth();
  const router = useRouter();
  const [wardCode, setWardCode] = useState("ward-01");
  const [wards, setWards] = useState<WardSummary[]>([]);
  const [wardError, setWardError] = useState(false);
  const live = resolveApiConfig().mode === "live";

  useEffect(() => {
    if (!live) return;
    let active = true;
    getApiClient().listWards().then((items) => {
      if (!active) return;
      setWards(items);
      if (items.length) setWardCode(items[0].id);
    }).catch(() => {
      if (active) setWardError(true);
    });
    return () => { active = false; };
  }, [live]);

  const workflowRef = useRef<HTMLElement | null>(null);
  const [workflowVisible, setWorkflowVisible] = useState(false);

  useEffect(() => {
    const el = workflowRef.current;
    if (!el) return;
 if (
  typeof window === "undefined" ||
  !("IntersectionObserver" in window) ||
  window.matchMedia("(prefers-reduced-motion: reduce)").matches
) {
  const id = window.requestAnimationFrame(() => setWorkflowVisible(true));
  return () => window.cancelAnimationFrame(id);
}
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setWorkflowVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.15 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  function handleQuickStart(e: FormEvent) {
    e.preventDefault();
    if (user) {
      router.push(`/builder?wardId=${wardCode}`);
    } else {
      router.push("/login");
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#0c130f] text-white">
      {/* Full-screen Hero Wrapper */}
      <div className="relative flex min-h-screen flex-col justify-between overflow-hidden">
        {/* Top Navigation */}
        <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-4 py-4 sm:px-6 sm:py-5">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--civic-green-600)] text-white">
              <Compass className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-base font-bold tracking-tight text-white">CIVIC-BALANCE</span>
          </Link>

          <nav aria-label="Landing" className="hidden md:flex items-center gap-7 text-sm text-emerald-100/80">
            <a href="#how-it-works" className="hover:text-white transition-colors">
              How It Works
            </a>
            <a href="#wardwise" className="hover:text-white transition-colors">
              WARDWISE Engine
            </a>
            <Link href="/login" className="hover:text-white transition-colors">
              Sign In
            </Link>
          </nav>

          <div className="flex items-center gap-2.5">
            {user ? (
              <Link
                href={getHomeRouteForRole(user.role)}
                className="civic-press inline-flex items-center gap-1.5 rounded-lg bg-white px-4 py-2 text-xs font-bold text-[#0c130f] hover:bg-emerald-50"
              >
                <span>Open Workspace</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="rounded-lg border border-white/20 px-3.5 py-2 text-xs font-semibold text-white hover:bg-white/10"
                >
                  Sign In
                </Link>
                <Link
                  href="/login"
                  className="civic-press rounded-lg bg-white px-3.5 py-2 text-xs font-bold text-[#0c130f] hover:bg-emerald-50"
                >
                  Try Live Demo
                </Link>
              </>
            )}
          </div>
        </header>

        {/* Hero Section (slightly lowered centered composition + full-width resident crowd) */}
        <section className="relative flex flex-1 flex-col items-center justify-between text-center overflow-hidden">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-0 left-1/2 -translate-x-1/2 h-80 w-[640px] rounded-full bg-[var(--civic-green-600)]/20 blur-3xl"
          />

          <div className="relative z-10 mx-auto my-auto max-w-3xl px-4 pt-8 pb-4 sm:px-6 sm:pt-20">
            <h1 className="text-4xl font-extrabold tracking-tight text-white sm:text-5xl md:text-6xl">
              Plan{" "}
              <span className="relative inline-block">
                Together
                <svg
                  aria-hidden="true"
                  viewBox="0 0 220 18"
                  className="absolute -bottom-2 left-0 w-full h-3 text-emerald-400"
                  preserveAspectRatio="none"
                >
                  <path
                    d="M4 12 Q110 2 216 11"
                    stroke="currentColor"
                    strokeWidth="5"
                    strokeLinecap="round"
                    fill="none"
                  />
                </svg>
              </span>
            </h1>

            <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-emerald-100/80 sm:mt-6 sm:text-base">
              Residents design their own ward in a game-style interface. A community simulation tests
              every plan, a transparent score ranks it, and the municipality approves the best one.
            </p>

            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Link
                href="/login"
                className="civic-press inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-bold text-[#0c130f] shadow-lg hover:bg-emerald-50"
              >
                <Sparkles className="h-4 w-4 text-[var(--civic-green-700)]" aria-hidden="true" />
                <span>Try Live Demo</span>
              </Link>
              <a
                href="#how-it-works"
                className="civic-press inline-flex items-center gap-2 rounded-xl border border-white/20 bg-white/5 px-6 py-3 text-sm font-semibold text-white hover:bg-white/10"
              >
                <span>How It Works</span>
              </a>
            </div>

            <p className="mt-8 text-sm font-semibold tracking-wide text-emerald-200">
              Pick a synthetic ward and start building in under two minutes
            </p>

            <form
              onSubmit={handleQuickStart}
              className="mx-auto mt-3 flex max-w-md flex-col items-stretch gap-2 sm:flex-row sm:items-center"
            >
              <select
                aria-label="Choose a ward"
                value={wardCode}
                onChange={(e) => setWardCode(e.target.value)}
                className="flex-1 rounded-xl border border-white/20 bg-white/5 px-4 py-2.5 text-sm text-white focus:border-emerald-400 focus:outline-none"
              >
                {live ? (
                  wards.length ? wards.map((ward) => (
                    <option key={ward.id} value={ward.id} className="text-slate-900">
                      {ward.name}
                    </option>
                  )) : <option>{wardError ? "Wards unavailable" : "Loading wards…"}</option>
                ) : (
                  <>
                    <option value="ward-01" className="text-slate-900">
                      Ward 01 · Lowland Basin (Flooding)
                    </option>
                    <option value="ward-02" className="text-slate-900">
                      Ward 02 · Heat Island Core
                    </option>
                    <option value="ward-03" className="text-slate-900">
                      Ward 03 · Dry Ridge (Water Scarcity)
                    </option>
                    <option value="ward-04" className="text-slate-900">
                      Ward 04 · Market Corridor
                    </option>
                    <option value="ward-05" className="text-slate-900">
                      Ward 174 · Adyar–Guindy (Chennai)
                    </option>
                  </>
                )}
              </select>
              <button
                type="submit"
                disabled={live && !wards.length}
                className="civic-press rounded-xl bg-white px-5 py-2.5 text-sm font-bold text-[#0c130f] hover:bg-emerald-50"
              >
                Launch
              </button>
            </form>

            <a
              href="#how-it-works"
              aria-label="Scroll to How It Works"
              className="mt-6 inline-flex text-emerald-200/70 hover:text-white"
            >
              <ArrowDown className="h-5 w-5" aria-hidden="true" />
            </a>
          </div>

          <ResidentCrowdIllustration />
        </section>
      </div>

      {/* Same Dark Background Section */}
      <section
        id="how-it-works"
        ref={workflowRef}
        className="relative z-10 bg-[#0c130f] py-20 px-6 text-white"
      >
        <div
          className={`mx-auto max-w-6xl transition-all duration-700 ease-[var(--ease-civic)] ${
            workflowVisible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-6"
          }`}
        >
          <h2 className="text-center text-3xl font-bold tracking-tight text-white">
            From Resident Plan to Municipal Approval
          </h2>
          <p className="mx-auto mt-3 max-w-[65ch] text-center text-sm text-emerald-100/75">
            Every plan is tested by a deterministic community simulation and ranked by an explainable
            0–100 Plan Score—not by who shouts loudest.
          </p>

          <div id="wardwise" className="mt-12 grid gap-6 md:grid-cols-3">
            {[
              {
                Icon: Layers,
                title: "1. Build on the Ward Twin",
                body: "Place storm drains, rainwater tanks, bio-swales, trees, and streetlights on a 2.5D village grid or OpenStreetMap view with live green/red placement rules.",
                delay: "delay-75",
              },
              {
                Icon: Sparkles,
                title: "2. Simulate & Score",
                body: "Run a Storm Test replay and inspect before/after flood depth, water shortage days, and the weighted Plan ScoreCard (Impact, Feasibility, Equity, Environment, Support).",
                delay: "delay-150",
              },
              {
                Icon: ShieldCheck,
                title: "3. Optimize & Track",
                body: "Compare WARDWISE Scenarios A/B/C, enforce Youth Council responses, record mandatory approval reasons in a public log, and track estimated vs verified outcomes.",
                delay: "delay-200",
              },
            ].map(({ Icon, title, body, delay }) => (
              <article
                key={title}
                className={`civic-card rounded-2xl border border-white/15 bg-white/[0.04] p-6 backdrop-blur-xs transition-all duration-700 ease-[var(--ease-civic)] ${delay} ${
                  workflowVisible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-6"
                }`}
              >
                <Icon className="h-6 w-6 text-emerald-400" aria-hidden="true" />
                <h3 className="mt-3 text-base font-bold text-white">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-emerald-100/75">{body}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-white/10 bg-[#0c130f] px-6 py-6 text-center text-xs text-emerald-100/60">
        CIVIC-BALANCE · WARDWISE · HED8-THK-04 · Prototype uses synthetic ward data and simulated
        estimates.
      </footer>
    </div>
  );
}
