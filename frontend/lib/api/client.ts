import { buildSyntheticWardGrid, INTERVENTION_CATALOGUE } from "./builderFixtures";
import { buildMockSession, DEMO_USERS, SYNTHETIC_WARDS } from "./fixtures";
import { buildMockFairnessAudit } from "./fairnessFixtures";
import { SYNTHETIC_LEADERBOARD } from "./leaderboardFixtures";
import { buildMockOptimization } from "./optimizerFixtures";
import { buildMockScoreCard, buildMockSimResult } from "./simFixtures";
import { validatePlanLocally } from "@/lib/builder/validation";
import type {
  ApiErrorPayload,
  AuthSession,
  DecisionAction,
  DecisionLogEntry,
  FairnessAuditResponse,
  InterventionCatalogueItem,
  LeaderboardEntry,
  LeaderboardSortKey,
  LoginRequest,
  OptimizationComparisonResponse,
  OptimizationRunRequest,
  PlanInput,
  PlanRecord,
  PlanValidationResult,
  RegisterRequest,
  ScoreCard,
  SimResult,
  User,
  UserRole,
  WardSummary,
  WardTwinGrid,
} from "./types";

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

  constructor(config: ApiClientConfig = resolveApiConfig()) {
    this.config = config;
  }

  get mode(): "mock" | "live" {
    return this.config.mode;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    if (this.token) {
      headers.set("Authorization", `Bearer ${this.token}`);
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
        const parsed = (await res.json()) as Partial<ApiErrorPayload>;
        if (parsed.message) {
          payload = {
            code: parsed.code ?? payload.code,
            message: parsed.message,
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

    return this.request<AuthSession>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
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

    return this.request<AuthSession>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    });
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
    return this.request<WardSummary[]>("/api/wards");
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
      body: JSON.stringify(plan),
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
        method: "PUT",
        body: JSON.stringify(plan),
      });
    }
    return this.request<PlanRecord>("/api/plans", {
      method: "POST",
      body: JSON.stringify(plan),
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

    return this.request<PlanRecord>(`/api/plans/${planId}/submit`, {
      method: "POST",
    });
  }

  async simulatePlan(planId: string, plan: PlanInput): Promise<SimResult> {
    if (this.config.mode === "mock") {
      return buildMockSimResult(planId, plan);
    }
    return this.request<SimResult>(`/api/plans/${planId}/simulate`, {
      method: "POST",
      body: JSON.stringify(plan),
    });
  }

  async scorePlan(planId: string, plan: PlanInput): Promise<ScoreCard> {
    if (this.config.mode === "mock") {
      const sim = buildMockSimResult(planId, plan);
      return buildMockScoreCard(planId, plan, sim);
    }
    return this.request<ScoreCard>(`/api/plans/${planId}/score`, {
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
    return this.request<PlanInput>(`/api/plans/${planId}`);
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

    return this.request<DecisionLogEntry>("/api/decisions", {
      method: "POST",
      body: JSON.stringify({ planId, action, reason: reason.trim() }),
    });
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
    return this.request<OptimizationComparisonResponse>("/api/optimization/run", {
      method: "POST",
      body: JSON.stringify(request),
    });
  }

  async getFairnessAudit(budgetInr: number): Promise<FairnessAuditResponse> {
    if (this.config.mode === "mock") {
      return buildMockFairnessAudit(budgetInr);
    }
    return this.request<FairnessAuditResponse>(
      `/api/analytics/fairness?budget_inr=${encodeURIComponent(budgetInr)}`,
    );
  }
}

let sharedClient: CivicApiClient | null = null;

export function getApiClient(): CivicApiClient {
  if (!sharedClient) {
    sharedClient = new CivicApiClient();
  }
  return sharedClient;
}
