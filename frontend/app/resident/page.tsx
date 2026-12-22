"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { getApiClient } from "@/lib/api/client";
import type { WardSummary } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthContext";
import { useI18n } from "@/lib/i18n/I18nContext";

function formatLakhs(amountInr: number): string {
  return `Rs ${(amountInr / 100000).toFixed(2)} lakh`;
}

export default function ResidentHomePage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [wards, setWards] = useState<WardSummary[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<string>("ward-01");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listWards()
      .then((list) => {
        if (!active) return;
        setWards(list);
        if (user?.wardId && list.some((w) => w.id === user.wardId)) {
          setSelectedWardId(user.wardId);
        } else if (list.length > 0) {
          setSelectedWardId(list[0].id);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user?.wardId]);

  const selectedWard = wards.find((w) => w.id === selectedWardId) ?? wards[0];

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "youth_council"]}>
      <AppShell
        title={t("residentHomeTitle")}
        subtitle={t("residentHomeSubtitle")}
      >
        {loading ? (
          <p className="text-sm text-[var(--civic-slate-600)]">Loading synthetic wards...</p>
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <section aria-label="Ward selector" className="lg:col-span-2 space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--civic-slate-600)]">
                Synthetic Municipality (5 Wards)
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {wards.map((ward) => {
                  const selected = ward.id === selectedWard?.id;
                  return (
                    <button
                      key={ward.id}
                      type="button"
                      onClick={() => setSelectedWardId(ward.id)}
                      aria-pressed={selected}
                      className={`civic-card civic-press rounded-xl border p-4 text-left ${
                        selected
                          ? "border-[var(--civic-green-600)] bg-[var(--civic-green-50)]"
                          : "border-[var(--civic-slate-200)] bg-white hover:bg-[var(--civic-green-50)]/50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[var(--civic-green-700)]">
                          {ward.code}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              ward.isSynthetic
                                ? "bg-slate-100 text-slate-600"
                                : "bg-emerald-100 text-emerald-800"
                            }`}
                          >
                            {ward.isSynthetic ? "Synthetic" : "Real GIS"}
                          </span>
                          <span className="rounded bg-white px-2 py-0.5 text-xs text-[var(--civic-slate-600)] border border-[var(--civic-slate-200)]">
                            Need {Math.round(ward.needIndex * 100)}%
                          </span>
                        </div>
                      </div>
                      <p className="mt-1 font-semibold text-[var(--foreground)]">{ward.name}</p>
                      <p className="mt-1 text-xs text-[var(--civic-slate-600)]">
                        {ward.primaryIssue}
                      </p>
                      <div className="mt-3 grid grid-cols-3 gap-2 border-t border-[var(--civic-slate-200)]/70 pt-2.5 text-[11px]">
                        <div>
                          <span className="block text-[var(--civic-slate-500)]">Population</span>
                          <span className="font-semibold text-[var(--foreground)]">
                            {ward.population.toLocaleString()}
                          </span>
                        </div>
                        <div>
                          <span className="block text-[var(--civic-slate-500)]">Households</span>
                          <span className="font-semibold text-[var(--foreground)]">
                            {ward.households.toLocaleString()}
                          </span>
                        </div>
                        <div>
                          <span className="block text-[var(--civic-slate-500)]">Budget</span>
                          <span className="font-semibold text-[var(--foreground)]">
                            {formatLakhs(ward.municipalBudgetInr)}
                          </span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </section>

            {selectedWard && (
              <aside className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 h-fit">
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    selectedWard.isSynthetic
                      ? "bg-[var(--civic-green-100)] text-[var(--civic-green-800)]"
                      : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  {selectedWard.isSynthetic
                    ? "Selected Ward · Synthetic"
                    : "Selected Ward · Real GIS (GCC)"}
                </span>
                <h2 className="mt-3 text-lg font-bold text-[var(--foreground)]">
                  {selectedWard.name}
                </h2>
                <p className="mt-1 text-sm text-[var(--civic-slate-600)]">
                  {selectedWard.primaryIssue}
                </p>

                <dl className="mt-4 space-y-2 border-t border-[var(--civic-slate-200)] pt-4 text-sm">
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Population</dt>
                    <dd className="font-medium">{selectedWard.population.toLocaleString()}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Households</dt>
                    <dd className="font-medium">{selectedWard.households.toLocaleString()}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Need Index</dt>
                    <dd className="font-medium">{Math.round(selectedWard.needIndex * 100)}%</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">Municipal Budget</dt>
                    <dd className="font-medium">{formatLakhs(selectedWard.municipalBudgetInr)}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-[var(--civic-slate-600)]">CSR Climate Pool</dt>
                    <dd className="font-medium">{formatLakhs(selectedWard.csrPoolInr)}</dd>
                  </div>
                </dl>

                <Link
                  href={`/builder?wardId=${selectedWard.id}`}
                  className="civic-press mt-5 block w-full rounded-lg bg-[var(--civic-green-600)] px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-[var(--civic-green-700)]"
                >
                  {t("openBuilder")}
                </Link>
                <Link
                  href="/leaderboard"
                  className="mt-2 block w-full rounded-lg border border-[var(--civic-slate-200)] px-4 py-2 text-center text-sm font-medium text-[var(--foreground)] hover:bg-[var(--civic-green-50)]"
                >
                  {t("viewLeaderboard")}
                </Link>
              </aside>
            )}
          </div>
        )}
      </AppShell>
    </RoleGuard>
  );
}
