import {
  adaptAuthSession,
  adaptCatalogue,
  adaptComment,
  adaptCouncilRecommendation,
  adaptDecisionLogEntry,
  adaptFairnessAudit,
  adaptLeaderboard,
  adaptNotification,
  adaptOptimizationComparison,
  adaptPlanInput,
  adaptPlanRecord,
  adaptScoreCard,
  adaptSimResult,
  adaptSmsRecord,
  adaptTrackedProject,
  adaptUser,
  adaptValidationResult,
  adaptWallet,
  adaptWards,
  adaptWardTwin,
  extractApiErrorMessage,
  toBackendDecisionAction,
  toBackendPlacements,
} from "./adapters";
import { buildSyntheticWardGrid, INTERVENTION_CATALOGUE } from "./builderFixtures";
import { buildMockSession, DEMO_USERS, SYNTHETIC_WARDS } from "./fixtures";
import { buildMockFairnessAudit } from "./fairnessFixtures";
import { SYNTHETIC_LEADERBOARD } from "./leaderboardFixtures";
import { buildMockOptimization } from "./optimizerFixtures";
import { buildMockScoreCard, buildMockSimResult } from "./simFixtures";
import { validatePlanLocally } from "@/lib/builder/validation";
import type {
  ApiErrorPayload,
  AppNotification,
  AuthSession,
  CouncilRecommendation,
  DecisionAction,
  DecisionLogEntry,
  EndorsementWallet,
  FairnessAuditResponse,
  InterventionCatalogueItem,
  LeaderboardEntry,
  LeaderboardSortKey,
  LoginRequest,
  OptimizationComparisonResponse,
  OptimizationRunRequest,
  PlanComment,
  PlanInput,
  PlanRecord,
  PlanValidationResult,
  RegisterRequest,
  ScoreCard,
  SimResult,
  SmsSimulationRecord,
  TrackedProject,
  User,
  UserRole,
  WardSummary,
  WardTwinGrid,
} from "./types";

type JsonObj = Record<string, unknown>;

export class ApiClientError extends Error {
  readonly status: number;
  readonly payload: ApiErrorPayload;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = "ApiClientError";
    this.status = status;
    this.payload = payload;
  }
}

export interface ApiClientConfig {
  mode: "mock" | "live";
  baseUrl: string;
}

export function resolveApiConfig(): ApiClientConfig {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
  const explicitMode = process.env.NEXT_PUBLIC_API_MODE;
  const mode = explicitMode === "live" && baseUrl ? "live" : "mock";
  return { mode, baseUrl };
}

function inferRoleFromEmail(email: string): UserRole {
  const normalized = email.toLowerCase();
  if (normalized.includes("municipal")) return "municipal";
  if (normalized.includes("analyst")) return "analyst";
  if (normalized.includes("youth")) return "youth_council";
  return "resident";
}

function maskPhone(phone: string): string {
  const digits = phone.replace(/\D/g, "");
  return digits.length >= 4 ? `******${digits.slice(-4)}` : "******0000";
}

export class CivicApiClient {
  private readonly config: ApiClientConfig;
  private token: string | null = null;
  private mockPlanStatuses = new Map<string, LeaderboardEntry["status"]>();
  private mockDecisionLog: DecisionLogEntry[] = [
    {
      id: "dec-seed-01",
      planId: "plan-w03-water",
      planTitle: "Rainwater Storage & Recharge",
      wardId: "ward-03",
      action: "approved",
      reason: "Addresses dry-season water shortage in Ward 03 with strong equity reach.",
      planScore: 73.2,
      officerName: "Commissioner R. Selvam",
      createdAt: "2026-12-20T09:30:00.000Z",
    },
  ];
  // Synced with config/rubric.yaml (100 credits/round, max 5 votes/plan = 25 credits max per plan)
  private mockWallet: EndorsementWallet = {
    totalCredits: 100,
    remainingCredits: 100,
    perPlanVoteCap: 5,
    votesByPlan: {},
  };
  private mockSupportAdditions = new Map<string, number>();
  private mockComments: PlanComment[] = [
    {
      id: "cmt-seed-01",
      planId: "plan-w01-drainage",
      authorName: "Senthil V.",
      language: "ta",
      body: "தாழ்வான பகுதியில் மழைநீர் வடிகால் அமைப்பது மிகவும் அவசியம்.",
      createdAt: "2026-12-20T11:00:00.000Z",
    },
    {
      id: "cmt-seed-02",
      planId: "plan-w01-drainage",
      authorName: "Lakshmi N.",
      language: "en",
      body: "Pairing the storm drain with a bio-swale keeps water out of the school lane.",
      createdAt: "2026-12-20T12:15:00.000Z",
    },
  ];
  private mockSmsLog: SmsSimulationRecord[] = [];
  private mockCouncilRecommendations: CouncilRecommendation[] = [
    {
      id: "counc-seed-01",
      planId: "plan-w01-drainage",
      planTitle: "Drainage First + Bio-Swale",
      wardId: "ward-01",
      recommendation: "Endorse with 2050 storm-intensity buffer",
      climateLensNotes:
        "Bio-swale + percolation pits protect groundwater recharge over 25-year horizon.",
      submittedBy: "Karthik S. (Youth Council)",
      createdAt: "2026-12-20T14:00:00.000Z",
    },
  ];
  private mockTrackedProjects: TrackedProject[] = [
    {
      id: "proj-w03-water",
      planId: "plan-w03-water",
      title: "Rainwater Storage & Recharge",
      wardId: "ward-03",
      status: "in_progress",
      plannedSpendInr: 365000,
      actualSpendInr: 180000,
      milestones: [
        { id: "m1", title: "Site survey & public land clearance", status: "completed", targetDate: "2026-12-10" },
        { id: "m2", title: "Tank civil works & recharge pit excavation", status: "in_progress", targetDate: "2027-01-15" },
        { id: "m3", title: "Commissioning & ward handover", status: "pending", targetDate: "2027-02-01" },
      ],
      outcomes: {
        estimated: "Water shortage days reduced from 28d to 11d (Simulation)",
        planned: "2 rainwater tanks + 1 percolation pit serving 340 households",
        verified: "Pending post-monsoon field audit (0 verified yet)",
      },
    },
  ];
  private mockNotifications: AppNotification[] = [
    {
      id: "notif-seed-01",
      title: "Youth Council Review Pending",
      body: "Drainage First + Bio-Swale has a Youth Council climate recommendation awaiting municipal response.",
      read: false,
      createdAt: "2026-12-20T14:05:00.000Z",
    },
    {
      id: "notif-seed-02",
      title: "Project Approved in Ward 03",
      body: "Rainwater Storage & Recharge moved to implementation tracking.",
      read: false,
      createdAt: "2026-12-20T09:35:00.000Z",
    },
  ];

  constructor(config: ApiClientConfig = resolveApiConfig()) {
    this.config = config;
  }

  get mode(): "mock" | "live" {
    return this.config.mode;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  private getEffectiveToken(): string | null {
    if (this.token) return this.token;
    if (typeof window !== "undefined") {
      try {
        const raw = window.localStorage.getItem("civic_balance_session");
        if (raw) {
          const parsed = JSON.parse(raw) as { accessToken?: string };
          if (parsed?.accessToken) {
            this.token = parsed.accessToken;
            return this.token;
          }
        }
      } catch {
        // Ignore malformed localStorage entry
      }
    }
    return null;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    const token = this.getEffectiveToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const res = await fetch(`${this.config.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!res.ok) {
      let payload: ApiErrorPayload = {
        code: `HTTP_${res.status}`,
        message: res.statusText || "Request failed",
      };
      try {
        const parsed = (await res.json()) as JsonObj;
        const message = extractApiErrorMessage(parsed, payload.message);
        payload = {
          code: typeof parsed.error === "string" ? parsed.error : typeof parsed.code === "string" ? parsed.code : payload.code,
          message,
          details: parsed,
        };
      } catch {
        // Keep fallback HTTP error payload when body is not JSON.
      }
      throw new ApiClientError(res.status, payload);
    }

    return (await res.json()) as T;
  }

  async login(input: LoginRequest): Promise<AuthSession> {
    if (this.config.mode === "mock") {
      if (!input.email.trim() || !input.password.trim()) {
        throw new ApiClientError(400, {
          code: "INVALID_CREDENTIALS",
          message: "Email and password are required.",
        });
      }
      const role = inferRoleFromEmail(input.email);
      return buildMockSession(role, undefined, input.email);
    }

    const raw = await this.request<JsonObj>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
    return adaptAuthSession(raw);
  }

  async register(input: RegisterRequest): Promise<AuthSession> {
    if (this.config.mode === "mock") {
      if (!input.name.trim() || !input.email.trim() || !input.password.trim()) {
        throw new ApiClientError(400, {
          code: "VALIDATION_ERROR",
          message: "Name, email, and password are required.",
        });
      }
      const session = buildMockSession(input.role, input.name, input.email);
      if (input.wardId) {
        session.user.wardId = input.wardId;
      }
      return session;
    }

    const raw = await this.request<JsonObj>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        name: input.name,
        email: input.email,
        password: input.password,
        role: input.role,
      }),
    });
    return adaptAuthSession(raw);
  }

  async getCurrentUser(): Promise<User> {
    if (this.config.mode === "mock") {
      const role = this.token?.replace("mock-jwt-", "") as UserRole | undefined;
      if (!role || !(role in DEMO_USERS)) {
        throw new ApiClientError(401, {
          code: "UNAUTHORIZED",
          message: "Not authenticated.",
        });
      }
      return DEMO_USERS[role];
    }

    const raw = await this.request<JsonObj>("/api/auth/me");
    return adaptUser(raw);
  }

  async listWards(): Promise<WardSummary[]> {
    if (this.config.mode === "mock") {
      return SYNTHETIC_WARDS;
    }
    const raw = await this.request<unknown>("/api/wards");
    return adaptWards(raw);
  }

  async getWardTwin(wardId: string): Promise<WardTwinGrid> {
    if (this.config.mode === "mock") {
      return buildSyntheticWardGrid(wardId);
    }
    const raw = await this.request<JsonObj>(`/api/wards/${wardId}/twin`);
    return adaptWardTwin(raw);
  }

  async getCatalogue(): Promise<InterventionCatalogueItem[]> {
    if (this.config.mode === "mock") {
      return INTERVENTION_CATALOGUE;
    }
    const raw = await this.request<unknown>("/api/catalogue");
    return adaptCatalogue(raw);
  }

  async validatePlan(plan: PlanInput): Promise<PlanValidationResult> {
    if (this.config.mode === "mock") {
      const ward = SYNTHETIC_WARDS.find((w) => w.id === plan.wardId) ?? SYNTHETIC_WARDS[0];
      const grid = buildSyntheticWardGrid(ward.id);
      return validatePlanLocally(grid, ward, INTERVENTION_CATALOGUE, plan);
    }
    const raw = await this.request<JsonObj>("/api/plans/validate", {
      method: "POST",
      body: JSON.stringify({
        ward_id: plan.wardId,
        title: plan.title,
        budget_pool: plan.budgetPool,
        placements: toBackendPlacements(plan.placements),
      }),
    });
    return adaptValidationResult(raw);
  }

  async savePlanDraft(plan: PlanInput, existingPlanId?: string): Promise<PlanRecord> {
    if (this.config.mode === "mock") {
      const byId = new Map(INTERVENTION_CATALOGUE.map((c) => [c.id, c]));
      const totalCostInr = plan.placements.reduce(
        (sum, p) => sum + (byId.get(p.interventionId)?.costInr ?? 0),
        0,
      );
      const estimatedDays = plan.placements.reduce(
        (max, p) => Math.max(max, byId.get(p.interventionId)?.buildTimeDays ?? 0),
        0,
      );
      return {
        id: existingPlanId ?? `plan-${Date.now()}`,
        wardId: plan.wardId,
        title: plan.title,
        budgetPool: plan.budgetPool,
        placements: plan.placements,
        status: "draft",
        totalCostInr,
        estimatedDays,
        updatedAt: new Date().toISOString(),
      };
    }

    if (existingPlanId) {
      const raw = await this.request<JsonObj>(`/api/plans/${existingPlanId}`, {
        method: "PUT",
        body: JSON.stringify({
          title: plan.title,
          placements: toBackendPlacements(plan.placements),
        }),
      });
      return adaptPlanRecord(raw);
    }
    const raw = await this.request<JsonObj>("/api/plans", {
      method: "POST",
      body: JSON.stringify({
        ward_id: plan.wardId,
        title: plan.title,
        budget_pool: plan.budgetPool,
        placements: toBackendPlacements(plan.placements),
      }),
    });
    return adaptPlanRecord(raw);
  }

  async submitPlan(planId: string, plan: PlanInput): Promise<PlanRecord> {
    if (this.config.mode === "mock") {
      const validation = await this.validatePlan(plan);
      if (!validation.valid) {
        throw new ApiClientError(422, {
          code: "PLAN_GATE_FAILED",
          message: validation.gateFailures[0] ?? "Plan failed hard gates.",
          details: { gateFailures: validation.gateFailures },
        });
      }
      const saved = await this.savePlanDraft(plan, planId);
      return { ...saved, status: "submitted" };
    }

    const raw = await this.request<JsonObj>(`/api/plans/${planId}/submit`, {
      method: "POST",
    });
    return adaptPlanRecord(raw);
  }

  async simulatePlan(planId: string, plan: PlanInput): Promise<SimResult> {
    if (this.config.mode === "mock") {
      return buildMockSimResult(planId, plan);
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}/simulate`, {
      method: "POST",
      body: JSON.stringify({
        placements: toBackendPlacements(plan.placements),
      }),
    });
    return adaptSimResult(planId, raw);
  }

  async scorePlan(planId: string, plan: PlanInput): Promise<ScoreCard> {
    if (this.config.mode === "mock") {
      const sim = buildMockSimResult(planId, plan);
      return buildMockScoreCard(planId, plan, sim);
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}/score`, {
      method: "POST",
      body: JSON.stringify({
        placements: toBackendPlacements(plan.placements),
      }),
    });
    return adaptScoreCard(planId, raw);
  }

  async listLeaderboard(
    wardId?: string,
    sortBy: LeaderboardSortKey = "score",
  ): Promise<LeaderboardEntry[]> {
    if (this.config.mode === "mock") {
      const filtered = wardId
        ? SYNTHETIC_LEADERBOARD.filter((e) => e.wardId === wardId)
        : [...SYNTHETIC_LEADERBOARD];
      return filtered
        .map((e) => ({
          ...e,
          supportVotes: e.supportVotes + (this.mockSupportAdditions.get(e.planId) ?? 0),
          status: this.mockPlanStatuses.get(e.planId) ?? e.status,
        }))
        .sort((a, b) => {
          if (sortBy === "cost") return a.totalCostInr - b.totalCostInr;
          if (sortBy === "support") return b.supportVotes - a.supportVotes;
          return b.scoreCard.totalScore - a.scoreCard.totalScore;
        });
    }
    const params = new URLSearchParams();
    if (wardId) params.set("ward_id", wardId);
    params.set("sort_by", sortBy);
    const raw = await this.request<unknown>(`/api/leaderboard?${params.toString()}`);
    return adaptLeaderboard(raw);
  }

  async getPlanForFork(planId: string): Promise<PlanInput | null> {
    if (this.config.mode === "mock") {
      const entry = SYNTHETIC_LEADERBOARD.find((e) => e.planId === planId);
      if (!entry) return null;
      return {
        wardId: entry.wardId,
        title: `Fork of ${entry.title}`,
        budgetPool: entry.budgetPool,
        placements: entry.placements.map((p) => ({ ...p })),
      };
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}`);
    return adaptPlanInput(raw);
  }

  async submitDecision(
    planId: string,
    action: DecisionAction,
    reason: string,
  ): Promise<DecisionLogEntry> {
    if (!reason.trim()) {
      throw new ApiClientError(422, {
        code: "REASON_REQUIRED",
        message: "A written reason is mandatory for every municipal decision.",
      });
    }

    if (this.config.mode === "mock") {
      if (this.token !== "mock-jwt-municipal") {
        throw new ApiClientError(403, {
          code: "FORBIDDEN",
          message: "Only municipal officers can record funding decisions.",
        });
      }
      const plan = SYNTHETIC_LEADERBOARD.find((e) => e.planId === planId);
      const entry: DecisionLogEntry = {
        id: `dec-${Date.now()}`,
        planId,
        planTitle: plan?.title ?? planId,
        wardId: plan?.wardId ?? "ward-01",
        action,
        reason: reason.trim(),
        planScore: plan?.scoreCard.totalScore ?? 0,
        officerName: DEMO_USERS.municipal.name,
        createdAt: new Date().toISOString(),
      };
      this.mockPlanStatuses.set(planId, action);
      this.mockDecisionLog = [entry, ...this.mockDecisionLog];
      return entry;
    }

    const raw = await this.request<JsonObj>("/api/decisions", {
      method: "POST",
      body: JSON.stringify({
        plan_id: planId,
        action: toBackendDecisionAction(action),
        reason: reason.trim(),
      }),
    });
    return adaptDecisionLogEntry(raw);
  }

  async listDecisionLog(): Promise<DecisionLogEntry[]> {
    if (this.config.mode === "mock") {
      return [...this.mockDecisionLog];
    }
    const raw = await this.request<JsonObj>("/api/decision-log");
    const entries = Array.isArray(raw.entries) ? (raw.entries as JsonObj[]) : [];
    return entries.map(adaptDecisionLogEntry);
  }

  async runOptimization(
    request: OptimizationRunRequest,
  ): Promise<OptimizationComparisonResponse> {
    if (this.config.mode === "mock") {
      return buildMockOptimization(request);
    }
    const raw = await this.request<JsonObj>("/api/optimization/run", {
      method: "POST",
      body: JSON.stringify({
        budget_inr: request.budgetInr,
        min_high_need_wards: request.minHighNeedWards,
      }),
    });
    return adaptOptimizationComparison(raw);
  }

  async getFairnessAudit(budgetInr: number): Promise<FairnessAuditResponse> {
    if (this.config.mode === "mock") {
      return buildMockFairnessAudit(budgetInr);
    }
    const [raw, wardsRaw] = await Promise.all([
      this.request<JsonObj>(`/api/analytics/fairness?budget_inr=${encodeURIComponent(budgetInr)}`),
      this.request<unknown>("/api/wards"),
    ]);
    return adaptFairnessAudit(raw, wardsRaw, budgetInr);
  }

  async getEndorsementWallet(): Promise<EndorsementWallet> {
    if (this.config.mode === "mock") {
      return {
        ...this.mockWallet,
        votesByPlan: { ...this.mockWallet.votesByPlan },
      };
    }
    const raw = await this.request<JsonObj>("/api/endorsements/wallet");
    return adaptWallet(raw);
  }

  async endorsePlan(planId: string, votes: number): Promise<EndorsementWallet> {
    if (this.config.mode === "mock") {
      if (!Number.isInteger(votes) || votes < 1) {
        throw new ApiClientError(422, {
          code: "INVALID_VOTES",
          message: "Select at least 1 vote.",
        });
      }
      if (votes > this.mockWallet.perPlanVoteCap) {
        throw new ApiClientError(422, {
          code: "CAP_EXCEEDED",
          message: `Maximum ${this.mockWallet.perPlanVoteCap} votes allowed per plan.`,
        });
      }
      if (this.mockWallet.votesByPlan[planId]) {
        throw new ApiClientError(409, {
          code: "ALREADY_VOTED",
          message: "One ballot per plan per round is enforced.",
        });
      }
      const creditCost = votes * votes;
      if (creditCost > this.mockWallet.remainingCredits) {
        throw new ApiClientError(422, {
          code: "INSUFFICIENT_CREDITS",
          message: `Requires ${creditCost} credits, but only ${this.mockWallet.remainingCredits} remaining.`,
        });
      }
      this.mockWallet = {
        ...this.mockWallet,
        remainingCredits: this.mockWallet.remainingCredits - creditCost,
        votesByPlan: { ...this.mockWallet.votesByPlan, [planId]: votes },
      };
      this.mockSupportAdditions.set(
        planId,
        (this.mockSupportAdditions.get(planId) ?? 0) + votes,
      );
      return this.getEndorsementWallet();
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}/endorse`, {
      method: "POST",
      body: JSON.stringify({ votes }),
    });
    return adaptWallet(raw);
  }

  async listPlanComments(planId: string): Promise<PlanComment[]> {
    if (this.config.mode === "mock") {
      return this.mockComments.filter((c) => c.planId === planId);
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}/comments`);
    const list = Array.isArray(raw.comments) ? (raw.comments as JsonObj[]) : [];
    return list.map(adaptComment);
  }

  async postPlanComment(
    planId: string,
    language: "en" | "ta",
    body: string,
  ): Promise<PlanComment> {
    if (!body.trim()) {
      throw new ApiClientError(422, {
        code: "EMPTY_COMMENT",
        message: "Comment text cannot be empty.",
      });
    }
    if (this.config.mode === "mock") {
      const comment: PlanComment = {
        id: `cmt-${Date.now()}`,
        planId,
        authorName: DEMO_USERS.resident.name,
        language,
        body: body.trim(),
        createdAt: new Date().toISOString(),
      };
      this.mockComments = [comment, ...this.mockComments];
      return comment;
    }
    const raw = await this.request<JsonObj>(`/api/plans/${planId}/comments`, {
      method: "POST",
      body: JSON.stringify({ language, text: body.trim() }),
    });
    return adaptComment(raw);
  }

  async listSmsLog(): Promise<SmsSimulationRecord[]> {
    if (this.config.mode === "mock") {
      return [...this.mockSmsLog];
    }
    const raw = await this.request<JsonObj>("/api/sms/log");
    const list = Array.isArray(raw.messages) ? (raw.messages as JsonObj[]) : [];
    return list.map(adaptSmsRecord);
  }

  async simulateSmsCommand(phone: string, command: string): Promise<SmsSimulationRecord> {
    if (!command.trim()) {
      throw new ApiClientError(422, {
        code: "EMPTY_SMS",
        message: "SMS command cannot be empty.",
      });
    }
    if (this.config.mode === "mock") {
      const clean = command.trim();
      const upper = clean.toUpperCase();
      let reply = "SIMULATED: Reply ENDORSE <PLAN> <VOTES>, REPORT <WARD> <ISSUE>, or STATUS.";
      if (upper.startsWith("ENDORSE") || upper.startsWith("VOTE")) {
        reply = `SIMULATED: Recorded quadratic endorsement via SMS (${clean}).`;
      } else if (upper.startsWith("REPORT")) {
        reply = `SIMULATED: Logged ward issue report (${clean}) for triage.`;
      } else if (upper.startsWith("STATUS")) {
        reply = "SIMULATED: Ward 01 top plan 'Drainage First + Bio-Swale' is under review.";
      }
      const record: SmsSimulationRecord = {
        id: `sms-${Date.now()}`,
        phoneMasked: maskPhone(phone),
        command: clean,
        reply,
        isSimulated: true,
        createdAt: new Date().toISOString(),
      };
      this.mockSmsLog = [record, ...this.mockSmsLog];
      return record;
    }
    const raw = await this.request<JsonObj>("/api/sms/simulate", {
      method: "POST",
      body: JSON.stringify({
        phone_masked: maskPhone(phone),
        message: command.trim(),
      }),
    });
    return adaptSmsRecord(raw);
  }

  async listCouncilRecommendations(): Promise<CouncilRecommendation[]> {
    if (this.config.mode === "mock") {
      return [...this.mockCouncilRecommendations];
    }
    const raw = await this.request<JsonObj>("/api/council/recommendations");
    const list = Array.isArray(raw.recommendations) ? (raw.recommendations as JsonObj[]) : [];
    return list.map(adaptCouncilRecommendation);
  }

  async submitCouncilRecommendation(
    planId: string,
    recommendation: string,
    climateLensNotes: string,
  ): Promise<CouncilRecommendation> {
    if (!recommendation.trim() || !climateLensNotes.trim()) {
      throw new ApiClientError(422, {
        code: "INVALID_RECOMMENDATION",
        message: "Recommendation and climate-lens notes are required.",
      });
    }
    if (this.config.mode === "mock") {
      const plan = SYNTHETIC_LEADERBOARD.find((p) => p.planId === planId);
      const entry: CouncilRecommendation = {
        id: `counc-${Date.now()}`,
        planId,
        planTitle: plan?.title ?? planId,
        wardId: plan?.wardId ?? "ward-01",
        recommendation: recommendation.trim(),
        climateLensNotes: climateLensNotes.trim(),
        submittedBy: DEMO_USERS.youth_council.name,
        createdAt: new Date().toISOString(),
      };
      this.mockCouncilRecommendations = [entry, ...this.mockCouncilRecommendations];
      this.mockNotifications = [
        {
          id: `notif-${Date.now()}`,
          title: "New Youth Council Recommendation",
          body: `${entry.planTitle}: ${entry.recommendation}`,
          read: false,
          createdAt: new Date().toISOString(),
        },
        ...this.mockNotifications,
      ];
      return entry;
    }
    const lowerRec = recommendation.toLowerCase();
    const stance = lowerRec.includes("risk") || lowerRec.includes("flag")
      ? "flag_risk"
      : lowerRec.includes("modify") || lowerRec.includes("revise")
        ? "modify"
        : "endorse";
    const rationale = `${recommendation.trim()} — ${climateLensNotes.trim()}`.slice(0, 1000);
    const raw = await this.request<JsonObj>("/api/council/recommendations", {
      method: "POST",
      body: JSON.stringify({
        plan_id: planId,
        stance,
        climate_rationale: rationale,
      }),
    });
    return adaptCouncilRecommendation(raw);
  }

  async respondToCouncilRecommendation(
    recommendationId: string,
    responseText: string,
  ): Promise<CouncilRecommendation> {
    if (!responseText.trim()) {
      throw new ApiClientError(422, {
        code: "RESPONSE_REQUIRED",
        message: "A public on-record municipal response is mandatory.",
      });
    }
    if (this.config.mode === "mock") {
      let updated: CouncilRecommendation | null = null;
      this.mockCouncilRecommendations = this.mockCouncilRecommendations.map((item) => {
        if (item.id !== recommendationId) return item;
        updated = {
          ...item,
          municipalResponse: responseText.trim(),
          respondedBy: DEMO_USERS.municipal.name,
          respondedAt: new Date().toISOString(),
        };
        return updated;
      });
      if (!updated) {
        throw new ApiClientError(404, {
          code: "NOT_FOUND",
          message: "Recommendation not found.",
        });
      }
      this.mockNotifications = [
        {
          id: `notif-${Date.now()}`,
          title: "Municipal Response Recorded",
          body: `Responded to Youth Council on ${(updated as CouncilRecommendation).planTitle}.`,
          read: false,
          createdAt: new Date().toISOString(),
        },
        ...this.mockNotifications,
      ];
      return updated;
    }
    const raw = await this.request<JsonObj>(
      `/api/council/recommendations/${recommendationId}/respond`,
      {
        method: "POST",
        body: JSON.stringify({
          status: "accepted",
          response_text: responseText.trim(),
        }),
      },
    );
    return adaptCouncilRecommendation(raw);
  }

  async listTrackedProjects(): Promise<TrackedProject[]> {
    if (this.config.mode === "mock") {
      return [...this.mockTrackedProjects];
    }
    const raw = await this.request<JsonObj>("/api/projects");
    const list = Array.isArray(raw.projects) ? (raw.projects as JsonObj[]) : [];
    return list.map(adaptTrackedProject);
  }

  async listNotifications(): Promise<AppNotification[]> {
    if (this.config.mode === "mock") {
      return [...this.mockNotifications];
    }
    const raw = await this.request<JsonObj>("/api/notifications");
    const list = Array.isArray(raw.notifications) ? (raw.notifications as JsonObj[]) : [];
    return list.map(adaptNotification);
  }

  async markAllNotificationsRead(): Promise<AppNotification[]> {
    if (this.config.mode === "mock") {
      this.mockNotifications = this.mockNotifications.map((n) => ({ ...n, read: true }));
      return [...this.mockNotifications];
    }
    const raw = await this.request<JsonObj>("/api/notifications/read-all", {
      method: "POST",
    });
    const list = Array.isArray(raw.notifications) ? (raw.notifications as JsonObj[]) : [];
    return list.map(adaptNotification);
  }
}

let sharedClient: CivicApiClient | null = null;

export function getApiClient(): CivicApiClient {
  if (!sharedClient) {
    sharedClient = new CivicApiClient();
  }
  return sharedClient;
}
