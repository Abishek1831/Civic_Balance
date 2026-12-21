"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type { EndorsementWallet, LeaderboardEntry, PlanComment } from "@/lib/api/types";

function PlanDetailContent() {
  const params = useParams<{ id: string }>();
  const planId = params.id;

  const [plan, setPlan] = useState<LeaderboardEntry | null>(null);
  const [wallet, setWallet] = useState<EndorsementWallet | null>(null);
  const [comments, setComments] = useState<PlanComment[]>([]);
  const [votes, setVotes] = useState(1);
  const [endorseError, setEndorseError] = useState<string | null>(null);
  const [endorseSuccess, setEndorseSuccess] = useState<string | null>(null);

  const [commentLang, setCommentLang] = useState<"en" | "ta">("en");
  const [commentBody, setCommentBody] = useState("");
  const [commentError, setCommentError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const api = getApiClient();
    Promise.all([
      api.listLeaderboard(undefined, "score"),
      api.getEndorsementWallet(),
      api.listPlanComments(planId),
    ]).then(([allPlans, walletRes, commentList]) => {
      if (!active) return;
      setPlan(allPlans.find((p) => p.planId === planId) ?? null);
      setWallet(walletRes);
      setComments(commentList);
    });
    return () => {
      active = false;
    };
  }, [planId]);

  const creditCost = votes * votes;
  const alreadyVoted = Boolean(wallet?.votesByPlan[planId]);
  const exceedsCap = wallet ? votes > wallet.perPlanVoteCap : false;
  const exceedsBalance = wallet ? creditCost > wallet.remainingCredits : false;

  async function handleEndorse() {
    setEndorseError(null);
    setEndorseSuccess(null);
    try {
      const nextWallet = await getApiClient().endorsePlan(planId, votes);
      setWallet(nextWallet);
      const refreshed = await getApiClient().listLeaderboard(undefined, "score");
      setPlan(refreshed.find((p) => p.planId === planId) ?? null);
      setEndorseSuccess(`Endorsed with ${votes} vote(s) using ${creditCost} voice credits.`);
    } catch (err) {
      setEndorseError(err instanceof ApiClientError ? err.message : "Endorsement failed.");
    }
  }

  async function handlePostComment(e: FormEvent) {
    e.preventDefault();
    setCommentError(null);
    try {
      const created = await getApiClient().postPlanComment(planId, commentLang, commentBody);
      setComments((prev) => [created, ...prev]);
      setCommentBody("");
    } catch (err) {
      setCommentError(err instanceof ApiClientError ? err.message : "Failed to post comment.");
    }
  }

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "analyst", "youth_council"]}>
      <AppShell
        title={plan ? plan.title : "Plan Endorsement & Deliberation"}
        subtitle="Endorse with quadratic voice credits and deliberate in Tamil or English."
      >
        <div className="mb-4">
          <Link
            href="/leaderboard"
            className="text-xs font-semibold text-[var(--civic-green-700)] hover:underline"
          >
            ← Back to Leaderboard
          </Link>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          {/* Quadratic Endorsement Panel */}
          <section className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-[var(--foreground)]">
                Quadratic Endorsement
              </h2>
              {wallet && (
                <span
                  data-testid="credit-balance"
                  className="rounded-full bg-[var(--civic-green-100)] px-3 py-1 text-xs font-bold text-[var(--civic-green-800)]"
                >
                  {wallet.remainingCredits} / {wallet.totalCredits} credits left
                </span>
              )}
            </div>

            <p className="text-xs text-[var(--civic-slate-600)]">
              n votes cost n² voice credits. Maximum{" "}
              <strong>{wallet?.perPlanVoteCap ?? 4} votes</strong> per plan, one ballot per round.
            </p>

            {plan && (
              <p className="text-xs text-[var(--foreground)]">
                Current plan support: <strong>{plan.supportVotes} votes</strong> · Plan Score:{" "}
                <strong>{plan.scoreCard.totalScore}</strong>
              </p>
            )}

            <div className="rounded-lg bg-[var(--civic-green-50)] p-4">
              <label className="block text-xs font-semibold text-[var(--foreground)]">
                Votes to cast (1 – {wallet?.perPlanVoteCap ?? 4})
                <input
                  aria-label="Votes to cast"
                  type="number"
                  min={1}
                  max={10}
                  value={votes}
                  disabled={alreadyVoted}
                  onChange={(e) => setVotes(Math.max(1, Number(e.target.value) || 1))}
                  className="mt-1.5 block w-28 rounded-lg border border-[var(--civic-slate-200)] bg-white px-3 py-1.5 text-sm font-bold"
                />
              </label>

              <p className="mt-2 text-xs font-semibold text-[var(--civic-green-800)]" data-testid="quadratic-cost">
                Cost: {votes}² = {creditCost} credits
              </p>

              {(exceedsCap || exceedsBalance) && !alreadyVoted && (
                <p role="alert" className="mt-2 text-xs font-medium text-red-700">
                  {exceedsCap
                    ? `Exceeds per-plan cap of ${wallet?.perPlanVoteCap ?? 4} votes.`
                    : `Insufficient voice credits (need ${creditCost}, have ${wallet?.remainingCredits ?? 0}).`}
                </p>
              )}
            </div>

            {endorseError && (
              <p role="alert" className="rounded bg-red-50 px-3 py-2 text-xs text-red-700">
                {endorseError}
              </p>
            )}
            {endorseSuccess && (
              <p className="rounded bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
                ✓ {endorseSuccess}
              </p>
            )}

            <button
              type="button"
              disabled={alreadyVoted || exceedsCap || exceedsBalance}
              onClick={handleEndorse}
              className="w-full rounded-lg bg-[var(--civic-green-600)] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[var(--civic-green-700)] disabled:opacity-50"
            >
              {alreadyVoted
                ? `Ballot Submitted (${wallet?.votesByPlan[planId]} votes)`
                : `Submit ${votes} Vote(s) (${creditCost} Credits)`}
            </button>
          </section>

          {/* Multilingual Comments */}
          <section className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-4">
            <h2 className="text-base font-bold text-[var(--foreground)]">
              Resident Comments (Tamil / English)
            </h2>

            <form onSubmit={handlePostComment} className="space-y-3">
              <div className="flex items-center gap-3">
                <label className="text-xs font-medium text-[var(--civic-slate-600)]">
                  Language
                  <select
                    aria-label="Comment language"
                    value={commentLang}
                    onChange={(e) => setCommentLang(e.target.value as "en" | "ta")}
                    className="ml-2 rounded-lg border border-[var(--civic-slate-200)] bg-white px-2.5 py-1 text-xs"
                  >
                    <option value="en">English</option>
                    <option value="ta">தமிழ் (Tamil)</option>
                  </select>
                </label>
              </div>
              <textarea
                aria-label="Comment text"
                rows={2}
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
                placeholder="Share local context in Tamil or English..."
                className="w-full rounded-lg border border-[var(--civic-slate-200)] p-2.5 text-sm focus:border-[var(--civic-green-600)] focus:outline-none"
              />
              {commentError && (
                <p role="alert" className="text-xs text-red-700">
                  {commentError}
                </p>
              )}
              <button
                type="submit"
                className="rounded-lg bg-[var(--civic-green-600)] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[var(--civic-green-700)]"
              >
                Post Comment
              </button>
            </form>

            <div className="space-y-2.5 border-t border-[var(--civic-slate-200)] pt-3" data-testid="comment-list">
              {comments.map((c) => (
                <article
                  key={c.id}
                  className="rounded-lg border border-[var(--civic-slate-200)] bg-[var(--civic-green-50)]/40 p-3"
                >
                  <div className="flex items-center justify-between text-xs text-[var(--civic-slate-600)]">
                    <span className="font-semibold text-[var(--foreground)]">{c.authorName}</span>
                    <span className="rounded bg-white px-2 py-0.5 text-[10px] font-medium uppercase border border-[var(--civic-slate-200)]">
                      {c.language === "ta" ? "தமிழ்" : "EN"}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-[var(--foreground)]">{c.body}</p>
                </article>
              ))}
            </div>
          </section>
        </div>
      </AppShell>
    </RoleGuard>
  );
}

export default function PlanDetailPage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen flex items-center justify-center p-6">
          <p className="text-sm text-[var(--civic-slate-600)]">Loading plan details...</p>
        </main>
      }
    >
      <PlanDetailContent />
    </Suspense>
  );
}
