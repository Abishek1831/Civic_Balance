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
  OptimizationScenarioKey,
  OptimizationScenarioResult,
  PlanComment,
  PlanInput,
  PlanRecord,
  PlanStatus,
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

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type AnyRecord = Record<string, any>;

function mapDecisionAction(action: string): DecisionAction {
  if (action === "approve" || action === "approved") return "approved";
  if (action === "reject" || action === "rejected") return "rejected";
  return "deferred";
}

function mapCouncilRecommendation(raw: AnyRecord): CouncilRecommendation {
  return {
    id: String(raw.id),
    planId: String(raw.planId),
    planTitle: String(raw.planTitle ?? raw.planId),
    wardId: String(raw.wardId ?? "ward-01"),
    recommendation: String(raw.recommendation ?? "review"),
    climateLensNotes: String(raw.climateLens ?? ""),
    submittedBy: String(raw.reviewerName ?? "Youth Council"),
    createdAt: String(raw.createdAt ?? new Date().toISOString()),
    municipalResponse: raw.response?.responseText ?? undefined,
    respondedBy: raw.response?.responderName ?? undefined,
    respondedAt: raw.response?.createdAt ?? undefined,
  };
}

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
  if (explicitMode === "live" && !baseUrl) {
    throw new Error("NEXT_PUBLIC_API_BASE_URL is required for live mode.");
  }
  const mode = explicitMode === "live" ? "live" : "mock";
  return { mode, baseUrl };
}

function inferRoleFromEmail(email: string): UserRole {
  const normalized = email.toLowerCase();
  if (normalized.includes("municipal")) return "municipal";
  if (normalized.includes("analyst")) return "analyst";
  if (normalized.includes("youth")) return "youth_council";
  return "resident";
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
  private mockWallet: EndorsementWallet = {
    totalCredits: 25,
    remainingCredits: 25,
    perPlanVoteCap: 4,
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
        const parsed = (await res.json()) as Partial<ApiErrorPayload> & { detail?: unknown };
        const detailMsg =
          typeof parsed.detail === "string"
            ? parsed.detail
            : Array.isArray(parsed.detail) && parsed.detail.length > 0
              ? String((parsed.detail[0] as AnyRecord)?.msg ?? JSON.stringify(parsed.detail[0]))
              : undefined;
        const msg = parsed.message ?? detailMsg;
        if (msg) {
          payload = {
            code: parsed.code ?? payload.code,
            message: msg,
            details: parsed.details,
          };
        }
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

    const raw = await this.request<AnyRecord>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
    return {
      accessToken: String(raw.access_token ?? raw.accessToken),
      tokenType: "bearer",
      user: raw.user as User,
    };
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

    const raw = await this.request<AnyRecord>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        name: input.name,
        email: input.email,
        password: input.password,
        wardId: input.wardId,
      }),
    });
    return {
      accessToken: String(raw.access_token ?? raw.accessToken),
      tokenType: "bearer",
      user: raw.user as User,
    };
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

    return this.request<User>("/api/auth/me");
  }

  async listWards(): Promise<WardSummary[]> {
    if (this.config.mode === "mock") {
      return SYNTHETIC_WARDS;
    }
    const res = await this.request<AnyRecord>("/api/wards");
    const items: AnyRecord[] = Array.isArray(res) ? res : (res.wards ?? []);
    return items.map((w) => ({
      id: String(w.id),
      code: String(w.code),
      name: String(w.name),
      primaryIssue: String(w.primary_issue ?? w.primaryIssue ?? ""),
      households: Number(w.households ?? 0),
      population: Number(w.population ?? 0),
      municipalBudgetInr: Number(w.ward_budget_inr ?? w.municipalBudgetInr ?? 0),
      csrPoolInr: Number(w.csr_pool_inr ?? w.csrPoolInr ?? 0),
      needIndex: Number(w.need_index ?? w.needIndex ?? 0),
      isSynthetic: Boolean(w.isSynthetic ?? true),
    }));
  }

  async getWardTwin(wardId: string): Promise<WardTwinGrid> {
    if (this.config.mode === "mock") {
      return buildSyntheticWardGrid(wardId);
    }
    return this.request<WardTwinGrid>(`/api/wards/${wardId}/twin`);
  }

  async getCatalogue(): Promise<InterventionCatalogueItem[]> {
    if (this.config.mode === "mock") {
      return INTERVENTION_CATALOGUE;
    }
    return this.request<InterventionCatalogueItem[]>("/api/catalogue");
  }

  async validatePlan(plan: PlanInput): Promise<PlanValidationResult> {
    if (this.config.mode === "mock") {
      const ward = SYNTHETIC_WARDS.find((w) => w.id === plan.wardId) ?? SYNTHETIC_WARDS[0];
      const grid = buildSyntheticWardGrid(ward.id);
      return validatePlanLocally(grid, ward, INTERVENTION_CATALOGUE, plan);
    }
    return this.request<PlanValidationResult>("/api/plans/validate", {
      method: "POST",
      body: JSON.stringify({ ...plan, title: plan.title || "Draft Plan" }),
    });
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
      return this.request<PlanRecord>(`/api/plans/${existingPlanId}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: plan.title,
          budgetPool: plan.budgetPool,
          placements: plan.placements,
        }),
      });
    }
    return this.request<PlanRecord>("/api/plans", {
      method: "POST",
      body: JSON.stringify({
        ward_id: plan.wardId,
        title: plan.title,
        budget_pool: plan.budgetPool,
        placements: plan.placements,
      }),
    });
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

    return this.request<PlanRecord>(`/api/plans/${planId}/submit`, { method: "POST" });
  }

  async simulatePlan(planId: string, plan: PlanInput): Promise<SimResult> {
    if (this.config.mode === "mock") {
      return buildMockSimResult(planId, plan);
    }
    const previewId = planId.startsWith("draft-") ? planId : "draft-" + plan.wardId;
    return this.request<SimResult>(`/api/plans/${previewId}/simulate`, {
      method: "POST",
      body: JSON.stringify(plan),
    });
  }

  async scorePlan(planId: string, plan: PlanInput): Promise<ScoreCard> {
    if (this.config.mode === "mock") {
      const sim = buildMockSimResult(planId, plan);
      return buildMockScoreCard(planId, plan, sim);
    }
    const previewId = planId.startsWith("draft-") ? planId : "draft-" + plan.wardId;
    return this.request<ScoreCard>(`/api/plans/${previewId}/score`, {
      method: "POST",
      body: JSON.stringify(plan),
    });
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
    return this.request<LeaderboardEntry[]>(`/api/leaderboard?${params.toString()}`);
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
    const raw = await this.request<AnyRecord>(`/api/plans/${planId}`);
    return {
      wardId: String(raw.wardId),
      title: `Fork of ${String(raw.title)}`,
      budgetPool: raw.budgetPool === "csr" ? "csr" : "municipal",
      placements: raw.placements,
    };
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

    const raw = await this.request<AnyRecord>("/api/decisions", {
      method: "POST",
      body: JSON.stringify({ plan_id: planId, action, reason: reason.trim() }),
    });
    return {
      id: String(raw.id),
      planId: String(raw.planId ?? planId),
      planTitle: String(raw.planTitle ?? planId),
      wardId: String(raw.wardId ?? ""),
      action: mapDecisionAction(String(raw.action ?? action)),
      reason: String(raw.reason ?? reason.trim()),
      planScore: Number(raw.planScore ?? 0),
      officerName: String(raw.officerName ?? "Municipal Officer"),
      createdAt: String(raw.createdAt ?? new Date().toISOString()),
    };
  }

  async listDecisionLog(): Promise<DecisionLogEntry[]> {
    if (this.config.mode === "mock") {
      return [...this.mockDecisionLog];
    }
    return this.request<DecisionLogEntry[]>("/api/decision-log");
  }

  async runOptimization(
    request: OptimizationRunRequest,
  ): Promise<OptimizationComparisonResponse> {
    if (this.config.mode === "mock") {
      return buildMockOptimization(request);
    }
    const raw = await this.request<AnyRecord>("/api/optimization/compare", {
      method: "POST",
      body: JSON.stringify({
        budgetLimitInr: request.budgetInr,
        min_high_need_wards: request.minHighNeedWards,
      }),
    });
    const scenMap: AnyRecord = {
      A_popularity: raw.scenarios.popularity,
      B_need: raw.scenarios.need,
      C_balanced: raw.scenarios.balanced,
    };
    const order: OptimizationScenarioKey[] = ["A_popularity", "B_need", "C_balanced"];
    const labels: Record<OptimizationScenarioKey, { label: string; summary: string }> = {
      A_popularity: { label: "Scenario A · Popularity", summary: "Maximizes resident support votes" },
      B_need: { label: "Scenario B · Need-Weighted", summary: "Prioritizes high-need wards and equity" },
      C_balanced: { label: "Scenario C · WARDWISE Balanced", summary: "Balances Plan Score, need, environment & ward floor" },
    };
    const scenarios: OptimizationScenarioResult[] = order
      .filter((k) => k in scenMap)
      .map((k) => {
        const s = scenMap[k];
        const plans: AnyRecord[] = Array.isArray(s.selectedPlans) ? s.selectedPlans : [];
        const avgScore =
          plans.length > 0
            ? Number((plans.reduce((acc, p) => acc + Number(p.planScore ?? 0), 0) / plans.length).toFixed(1))
            : 0;
        const wardsCovered = new Set(plans.map((p) => p.wardId)).size;
        return {
          key: k,
          label: labels[k].label,
          objectiveSummary: labels[k].summary,
          totalCostInr: Number(s.totalCostInr ?? 0),
          wardsCovered,
          householdsHelped: plans.reduce((sum, p) => sum + p.estimatedHouseholdsBenefited, 0),
          averagePlanScore: avgScore,
          selectedPlans: plans.map((p) => ({
            planId: String(p.planId),
            wardId: String(p.wardId),
            title: String(p.title),
            costInr: Number(p.costInr ?? 0),
            planScore: Number(p.planScore ?? 0),
            supportVotes: Number(p.supportVotes ?? 0),
          })),
        };
      });
    const balanced = scenMap.C_balanced;
    const feasible = balanced ? balanced.feasible : true;
    return {
      feasible,
      budgetInr: Number(raw.budgetLimitInr ?? request.budgetInr),
      minHighNeedWards: Number(raw.min_high_need_wards ?? request.minHighNeedWards),
      infeasibilityReason: balanced?.infeasibilityReason ?? undefined,
      tradeoffExplanation: raw.differencesSummary.join(" "),
      scenarios,
    };
  }

  async getFairnessAudit(budgetInr: number): Promise<FairnessAuditResponse> {
    if (this.config.mode === "mock") {
      return buildMockFairnessAudit(budgetInr);
    }
    const [raw, wards] = await Promise.all([
      this.request<AnyRecord>("/api/analytics/fairness?include_geojson=true"),
      this.request<AnyRecord>("/api/wards"),
    ]);
    const wardBounds = new Map<string, number[]>();
    const wardCodes = new Map<string, string>();
    for (const feature of raw.geojson?.features ?? []) {
      const points = feature.geometry?.coordinates?.[0];
      if (!points?.length || !Array.isArray(points[0])) continue;
      const xs = points.map((point: number[]) => point[0]);
      const ys = points.map((point: number[]) => point[1]);
      wardBounds.set(String(feature.id ?? feature.properties?.id), [
        Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys),
      ]);
    }
    for (const w of (Array.isArray(wards) ? wards : wards.wards ?? []) as AnyRecord[]) {
      if (Array.isArray(w.bounds)) wardBounds.set(String(w.id), w.bounds);
      wardCodes.set(String(w.id), String(w.code ?? ""));
    }
    return {
      budgetInr,
      giniCoverage: Number(raw.giniOfCoverage ?? 0),
      top2SpendSharePercent: Number(raw.topTwoWardsSpendShare ?? 0) * 100,
      unfundedHighNeedWards: Array.isArray(raw.highNeedWardsWithoutFundedPlans) ? raw.highNeedWardsWithoutFundedPlans : [],
      warnings: Array.isArray(raw.warnings)
        ? raw.warnings.map((w) =>
            typeof w === "string" ? w : String((w as AnyRecord)?.message ?? ""),
          )
        : [],
      wards: ((raw.wardBreakdown ?? []) as AnyRecord[]).map((w) => {
        const wid = String(w.wardId);
        const b = wardBounds.get(wid) ?? [80.22, 13.04, 80.25, 13.07];
        return {
          wardId: wid,
          code: wardCodes.get(wid) ?? wid.toUpperCase(),
          name: String(w.wardName ?? wid),
          needIndex: Number(w.needIndex ?? 0),
          fundedSpendInr: Number(w.allocatedInr ?? 0),
          needCoverageRatio: Number(w.needCoverageRatio ?? 0),
          totalPlansCount: w.submittedPlansCount,
          selectedPlansCount: w.fundedPlansCount,
          bounds: { west: b[0], south: b[1], east: b[2], north: b[3] },
        };
      }),
    };
  }

  async getEndorsementWallet(): Promise<EndorsementWallet> {
    if (this.config.mode === "mock") {
      return {
        ...this.mockWallet,
        votesByPlan: { ...this.mockWallet.votesByPlan },
      };
    }
    const raw = await this.request<AnyRecord>("/api/voting/credits");
    return {
      totalCredits: Number(raw.creditsAllocated ?? 25),
      remainingCredits: Number(raw.creditsRemaining ?? 25),
      perPlanVoteCap: Number(raw.perPlanVoteCap ?? 5),
      votesByPlan: Object.fromEntries(raw.endorsements.map((e: AnyRecord) => [e.planId, e.votes])),
    };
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
    await this.request<AnyRecord>(`/api/plans/${planId}/endorse`, {
      method: "POST",
      body: JSON.stringify({ votes, idempotencyKey: crypto.randomUUID() }),
    });
    return this.getEndorsementWallet();
  }

  async listPlanComments(planId: string): Promise<PlanComment[]> {
    if (this.config.mode === "mock") {
      return this.mockComments.filter((c) => c.planId === planId);
    }
    return this.request<PlanComment[]>(`/api/plans/${planId}/comments`);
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
    return this.request<PlanComment>(`/api/plans/${planId}/comments`, {
      method: "POST",
      body: JSON.stringify({ language, body: body.trim() }),
    });
  }

  async listSmsLog(): Promise<SmsSimulationRecord[]> {
    if (this.config.mode === "mock") {
      return [...this.mockSmsLog];
    }
    const res = await this.request<AnyRecord>("/api/sms/logs");
    const items: AnyRecord[] = Array.isArray(res) ? res : (res.messages ?? []);
    return items.map((m) => ({
      id: String(m.id),
      phoneMasked: String(m.phone_masked ?? "******0000"),
      command: String(m.rawMessage ?? m.command ?? ""),
      reply: String(m.replyMessage ?? ""),
      isSimulated: true,
      createdAt: String(m.createdAt ?? m.created_at ?? new Date().toISOString()),
    }));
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
      if (upper.startsWith("ENDORSE")) {
        reply = `SIMULATED: Recorded quadratic endorsement via SMS (${clean}).`;
      } else if (upper.startsWith("REPORT")) {
        reply = `SIMULATED: Logged ward issue report (${clean}) for triage.`;
      } else if (upper.startsWith("STATUS")) {
        reply = "SIMULATED: Ward 01 top plan 'Drainage First + Bio-Swale' is under review.";
      }
      const masked = phone.length >= 4 ? `******${phone.slice(-4)}` : "******0000";
      const record: SmsSimulationRecord = {
        id: `sms-${Date.now()}`,
        phoneMasked: masked,
        command: clean,
        reply,
        isSimulated: true,
        createdAt: new Date().toISOString(),
      };
      this.mockSmsLog = [record, ...this.mockSmsLog];
      return record;
    }
    const masked = phone.length >= 4 ? `******${phone.slice(-4)}` : "******0000";
    const m = await this.request<AnyRecord>("/api/sms/simulate", {
      method: "POST",
      body: JSON.stringify({ phoneNumber: phone, message: command.trim() }),
    });
    return {
      id: String(m.logId),
      phoneMasked: masked,
      command: String(m.incoming ?? command.trim()),
      reply: String(m.replyMessage ?? ""),
      isSimulated: true,
      createdAt: String(m.createdAt ?? new Date().toISOString()),
    };
  }

  async listCouncilRecommendations(): Promise<CouncilRecommendation[]> {
    if (this.config.mode === "mock") {
      return [...this.mockCouncilRecommendations];
    }
    const res = await this.request<AnyRecord>("/api/council/reviews");
    const items: AnyRecord[] = Array.isArray(res) ? res : (res.recommendations ?? []);
    return items.map(mapCouncilRecommendation);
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
    const raw = await this.request<AnyRecord>("/api/council/reviews", {
      method: "POST",
      body: JSON.stringify({
        plan_id: planId,
        recommendation: recommendation.trim(),
        climateLens: climateLensNotes.trim(),
      }),
    });
    return mapCouncilRecommendation(raw);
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
    const raw = await this.request<AnyRecord>(
      `/api/council/reviews/${recommendationId}/respond`,
      {
        method: "POST",
        body: JSON.stringify({ decisionAlignment: "accepted", responseText: responseText.trim() }),
      },
    );
    return mapCouncilRecommendation(raw);
  }

  async listTrackedProjects(): Promise<TrackedProject[]> {
    if (this.config.mode === "mock") {
      return [...this.mockTrackedProjects];
    }
    const res = await this.request<AnyRecord>("/api/projects");
    const items: AnyRecord[] = Array.isArray(res) ? res : (res.projects ?? []);
    return items.map((p) => ({
      id: String(p.id),
      planId: String(p.planId),
      title: String(p.planTitle ?? p.planId),
      wardId: String(p.wardId),
      status: Number(p.completionPercent ?? 0) >= 100 ? "completed" : "in_progress",
      plannedSpendInr: Number(p.plannedExpenditureInr ?? 0),
      actualSpendInr: Number(p.actualExpenditureInr ?? 0),
      milestones: ((p.milestones ?? []) as AnyRecord[]).map((m) => ({
        id: String(m.id),
        title: String(m.name ?? m.title ?? ""),
        status: m.status,
        targetDate: String(m.targetDate ?? ""),
      })),
      outcomes: {
        estimated: String(p.outcome_labels?.estimated ?? ""),
        planned: String(p.outcome_labels?.planned ?? ""),
        verified: String(p.outcome_labels?.verified ?? ""),
      },
    }));
  }

  async listNotifications(): Promise<AppNotification[]> {
    if (this.config.mode === "mock") {
      return [...this.mockNotifications];
    }
    const res = await this.request<AnyRecord>("/api/notifications");
    const items: AnyRecord[] = Array.isArray(res) ? res : (res.notifications ?? []);
    return items.map((n) => ({
      id: String(n.id),
      title: String(n.title ?? "Civic Balance Update"),
      body: String(n.message ?? n.body ?? ""),
      read: Boolean(n.isRead ?? false),
      createdAt: String(n.created_at ?? n.createdAt ?? new Date().toISOString()),
    }));
  }

  async markAllNotificationsRead(): Promise<AppNotification[]> {
    if (this.config.mode === "mock") {
      this.mockNotifications = this.mockNotifications.map((n) => ({ ...n, read: true }));
      return [...this.mockNotifications];
    }
    await this.request("/api/notifications/read-all", { method: "POST" });
    return this.listNotifications();
  }
}

let sharedClient: CivicApiClient | null = null;

export function getApiClient(): CivicApiClient {
  if (!sharedClient) {
    sharedClient = new CivicApiClient();
  }
  return sharedClient;
}
