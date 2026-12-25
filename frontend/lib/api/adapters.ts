import type {
  AppNotification,
  AuthSession,
  CouncilRecommendation,
  DecisionAction,
  DecisionLogEntry,
  EndorsementWallet,
  FairnessAuditResponse,
  InterventionCatalogueItem,
  LeaderboardEntry,
  OptimizationComparisonResponse,
  OptimizationScenarioKey,
  OptimizationScenarioResult,
  PlanComment,
  PlanInput,
  PlanPlacement,
  PlanRecord,
  PlanStatus,
  PlanValidationResult,
  ProjectMilestone,
  ScoreCard,
  ScoreComponent,
  SimResult,
  SmsSimulationRecord,
  TrackedProject,
  User,
  UserRole,
  WardSummary,
  WardTwinGrid,
} from "./types";

type JsonObj = Record<string, unknown>;

const COMPONENT_LABELS: Record<ScoreComponent["key"], string> = {
  impact: "Impact",
  feasibility: "Feasibility",
  equity: "Equity",
  environment: "Environment",
  support: "Community Support",
};

const COMPONENT_ASSUMPTIONS: Record<ScoreComponent["key"], string> = {
  impact: "Weighted by baseline ward need and rupee efficiency.",
  feasibility: "Assumes up to 4 concurrent builders within 90-day target.",
  equity: "Service & infrastructure access only (no demographic targeting).",
  environment: "Water conservation, canopy gain, waste diverted, and flood risk.",
  support: "Capped at 10% weight with quadratic voice credits.",
};

const SCENARIO_META: Record<
  OptimizationScenarioKey,
  { label: string; summary: string }
> = {
  A_popularity: {
    label: "Scenario A · Popularity",
    summary: "Maximizes raw community votes without a high-need ward floor.",
  },
  B_need: {
    label: "Scenario B · Need Only",
    summary: "Maximizes need-weighted impact across wards.",
  },
  C_balanced: {
    label: "Scenario C · Balanced (WARDWISE)",
    summary: "Balances Plan Score, need, environment, and a high-need ward floor.",
  },
};

export function toBackendInterventionId(id: string): string {
  return id.trim().replaceAll("-", "_");
}

export function toFrontendInterventionId(id: string): string {
  return id.trim().replaceAll("_", "-");
}

export function toBackendDecisionAction(action: DecisionAction): "approve" | "reject" | "defer" {
  if (action === "approved") return "approve";
  if (action === "rejected") return "reject";
  return "defer";
}

export function toFrontendDecisionAction(action: string): DecisionAction {
  if (action === "approve" || action === "approved") return "approved";
  if (action === "reject" || action === "rejected") return "rejected";
  return "deferred";
}

export function toBackendPlacements(placements: PlanPlacement[]) {
  return placements.map((p) => ({
    type: toBackendInterventionId(p.interventionId),
    x: Math.round(p.x),
    y: Math.round(p.y),
  }));
}

export function toFrontendPlacements(raw: unknown): PlanPlacement[] {
  if (!Array.isArray(raw)) return [];
  return raw.map((item) => {
    const p = item as JsonObj;
    const rawType = String(p.type ?? p.interventionId ?? "");
    return {
      interventionId: toFrontendInterventionId(rawType),
      x: Number(p.x ?? 0),
      y: Number(p.y ?? 0),
    };
  });
}

export function extractApiErrorMessage(raw: unknown, fallback: string): string {
  if (raw && typeof raw === "object") {
    const obj = raw as JsonObj;
    if (typeof obj.message === "string" && obj.message.trim()) return obj.message;
    if (typeof obj.detail === "string" && obj.detail.trim()) return obj.detail;
    if (Array.isArray(obj.detail) && obj.detail.length > 0) {
      const first = obj.detail[0] as JsonObj;
      if (typeof first?.msg === "string") return first.msg;
    }
    if (typeof obj.error === "string" && obj.error.trim()) return obj.error;
  }
  return fallback;
}

export function adaptUser(raw: JsonObj): User {
  return {
    id: String(raw.id ?? raw.sub ?? ""),
    name: String(raw.name ?? ""),
    email: String(raw.email ?? ""),
    role: String(raw.role ?? "resident") as UserRole,
    wardId: raw.wardId ? String(raw.wardId) : raw.ward_id ? String(raw.ward_id) : undefined,
  };
}

export function adaptAuthSession(raw: JsonObj): AuthSession {
  return {
    accessToken: String(raw.accessToken ?? raw.access_token ?? ""),
    tokenType: "bearer",
    user: adaptUser((raw.user ?? {}) as JsonObj),
  };
}

export function adaptWards(raw: unknown): WardSummary[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as JsonObj)?.wards)
      ? ((raw as JsonObj).wards as unknown[])
      : [];
  return list.map((item) => {
    const w = item as JsonObj;
    return {
      id: String(w.id ?? ""),
      code: String(w.code ?? ""),
      name: String(w.name ?? ""),
      primaryIssue: String(w.primaryIssue ?? w.primary_issue ?? ""),
      households: Number(w.households ?? 0),
      population: Number(w.population ?? 0),
      municipalBudgetInr: Number(w.municipalBudgetInr ?? w.ward_budget_inr ?? 0),
      csrPoolInr: Number(w.csrPoolInr ?? w.csr_pool_inr ?? 0),
      needIndex: Number(w.needIndex ?? w.need_index ?? 0),
      isSynthetic: Boolean(w.isSynthetic ?? w.synthetic ?? true),
    };
  });
}

export function adaptWardBoundsMap(raw: unknown): Map<string, { west: number; south: number; east: number; north: number }> {
  const map = new Map<string, { west: number; south: number; east: number; north: number }>();
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as JsonObj)?.wards)
      ? ((raw as JsonObj).wards as unknown[])
      : [];
  for (const item of list) {
    const w = item as JsonObj;
    const id = String(w.id ?? "");
    const b = w.bounds;
    if (id && Array.isArray(b) && b.length === 4) {
      map.set(id, {
        west: Number(b[0]),
        south: Number(b[1]),
        east: Number(b[2]),
        north: Number(b[3]),
      });
    }
  }
  return map;
}

export function adaptWardTwin(raw: JsonObj): WardTwinGrid {
  const width = Number(raw.width ?? 24);
  const height = Number(raw.height ?? 16);
  const layers = (raw.layers ?? {}) as JsonObj;

  let existingAssets: string[][];
  if (Array.isArray(layers.existingAssets)) {
    existingAssets = layers.existingAssets as string[][];
  } else {
    existingAssets = Array.from({ length: height }, () => Array.from({ length: width }, () => ""));
    const assets = Array.isArray(raw.existing_assets) ? raw.existing_assets : [];
    for (const a of assets) {
      const obj = a as JsonObj;
      const ax = Number(obj.x ?? -1);
      const ay = Number(obj.y ?? -1);
      if (ay >= 0 && ay < height && ax >= 0 && ax < width) {
        existingAssets[ay][ax] = toFrontendInterventionId(String(obj.type ?? ""));
      }
    }
  }

  let geoBounds: WardTwinGrid["geoBounds"];
  if (raw.geoBounds && typeof raw.geoBounds === "object") {
    geoBounds = raw.geoBounds as WardTwinGrid["geoBounds"];
  } else if (Array.isArray(raw.bounds) && raw.bounds.length === 4) {
    geoBounds = {
      west: Number(raw.bounds[0]),
      south: Number(raw.bounds[1]),
      east: Number(raw.bounds[2]),
      north: Number(raw.bounds[3]),
    };
  }

  return {
    wardId: String(raw.wardId ?? raw.ward_id ?? ""),
    tileSizeMeters: Number(raw.tileSizeMeters ?? raw.tile_size_m ?? 10),
    width,
    height,
    isSynthetic: Boolean(raw.isSynthetic ?? raw.synthetic ?? true),
    geoBounds,
    layers: {
      elevation: (layers.elevation ?? []) as number[][],
      landUse: (layers.landUse ?? layers.land_use ?? []) as string[][],
      population: (layers.population ?? []) as number[][],
      ownership: (layers.ownership ?? []) as ("public" | "private")[][],
      existingAssets,
    },
  };
}

function normalizeCategory(raw: string): InterventionCatalogueItem["category"] {
  if (raw === "green_heat" || raw === "green") return "green";
  if (raw === "flood" || raw === "water" || raw === "waste" || raw === "lighting" || raw === "access") {
    return raw;
  }
  return "access";
}

export function adaptCatalogue(raw: unknown): InterventionCatalogueItem[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as JsonObj)?.interventions)
      ? ((raw as JsonObj).interventions as unknown[])
      : [];
  return list.map((item) => {
    const c = item as JsonObj;
    const rules = (c.placementRules ?? c.placement_rules ?? {}) as JsonObj;
    const forbidden = Array.isArray(rules.forbidden_land_use)
      ? rules.forbidden_land_use.map(String)
      : [];
    const minDistObj =
      rules.min_distance_m && typeof rules.min_distance_m === "object"
        ? (rules.min_distance_m as JsonObj)
        : {};
    const minDistValues = Object.values(minDistObj)
      .map(Number)
      .filter((n) => Number.isFinite(n));
    const minDistanceMeters =
      rules.minDistanceMeters !== undefined
        ? Number(rules.minDistanceMeters)
        : minDistValues.length > 0
          ? Math.max(...minDistValues)
          : 0;

    return {
      id: toFrontendInterventionId(String(c.id ?? "")),
      name: String(c.name ?? ""),
      nameTa: String(c.nameTa ?? c.name_ta ?? c.name ?? ""),
      category: normalizeCategory(String(c.category ?? "access")),
      costInr: Number(c.costInr ?? c.cost_inr ?? 0),
      buildTimeDays: Number(c.buildTimeDays ?? c.build_time_days ?? 0),
      effectRadiusMeters: Number(c.effectRadiusMeters ?? c.effect_radius_m ?? 0),
      capacity: Number(c.capacity ?? c.capacity_value ?? 0),
      placementRules: {
        publicLandOnly: Boolean(rules.publicLandOnly ?? rules.public_land_only ?? true),
        maxSlopePercent: Number(rules.maxSlopePercent ?? rules.max_slope_pct ?? 100),
        minDistanceMeters,
        disallowOnBuildingsOrRoads: Boolean(
          rules.disallowOnBuildingsOrRoads ??
            (forbidden.includes("building") || forbidden.includes("road")),
        ),
      },
    };
  });
}

export function adaptValidationResult(raw: JsonObj): PlanValidationResult {
  const rawResults = Array.isArray(raw.placementResults ?? raw.placement_results)
    ? ((raw.placementResults ?? raw.placement_results) as unknown[])
    : [];
  const errors = Array.isArray(raw.errors) ? raw.errors.map(String) : [];
  const missingDeps = Array.isArray(raw.missing_dependencies)
    ? raw.missing_dependencies.map(String)
    : [];
  const gateFailures = Array.isArray(raw.gateFailures ?? raw.gate_failures)
    ? ((raw.gateFailures ?? raw.gate_failures) as unknown[]).map(String)
    : [...errors, ...missingDeps];

  return {
    valid: Boolean(raw.valid) && gateFailures.length === 0,
    totalCostInr: Number(raw.totalCostInr ?? raw.total_cost_inr ?? 0),
    budgetLimitInr: Number(raw.budgetLimitInr ?? raw.budget_limit_inr ?? 0),
    gateFailures,
    placementResults: rawResults.map((item) => {
      const r = item as JsonObj;
      const p = (r.placement ?? r) as JsonObj;
      const reasons = Array.isArray(r.reasons) ? r.reasons.map(String) : [];
      return {
        x: Number(p.x ?? 0),
        y: Number(p.y ?? 0),
        interventionId: toFrontendInterventionId(String(p.type ?? p.interventionId ?? "")),
        valid: Boolean(r.valid),
        reason: typeof r.reason === "string" ? r.reason : reasons.join("; ") || "Valid placement",
      };
    }),
  };
}

export function adaptSimIndicators(rawSim: JsonObj): SimResult["indicators"] {
  if (rawSim.indicators && typeof rawSim.indicators === "object") {
    return rawSim.indicators as SimResult["indicators"];
  }
  const b = (rawSim.baseline ?? {}) as JsonObj;
  const a = (rawSim.after ?? {}) as JsonObj;
  return {
    householdsFloodedBefore: Number(b.flooded_households ?? 0),
    householdsFloodedAfter: Number(a.flooded_households ?? 0),
    waterShortageDaysBefore: Number(b.water_shortage_days ?? 0),
    waterShortageDaysAfter: Number(a.water_shortage_days ?? 0),
    wasteCoveragePercentBefore: Number(b.waste_coverage_pct ?? 0),
    wasteCoveragePercentAfter: Number(a.waste_coverage_pct ?? 0),
    canopyPercentBefore: Number(b.canopy_pct ?? 0),
    canopyPercentAfter: Number(a.canopy_pct ?? 0),
    roadLitPercentBefore: Number(b.lighting_pct ?? 0),
    roadLitPercentAfter: Number(a.lighting_pct ?? 0),
  };
}

export function adaptSimResult(planId: string, raw: JsonObj): SimResult {
  const replay = (raw.replay ?? {}) as JsonObj;
  const frames = (raw.waterDepthFrames ?? replay.after_frames ?? []) as number[][][];
  return {
    planId: String(raw.planId ?? planId),
    isSimulatedEstimate: true,
    indicators: adaptSimIndicators(raw),
    waterDepthFrames: frames,
  };
}

export function adaptScoreCard(planId: string, raw: JsonObj): ScoreCard {
  const gatesRaw = Array.isArray(raw.hard_gates) ? (raw.hard_gates as JsonObj[]) : [];
  const gateFailures = Array.isArray(raw.gateFailures)
    ? raw.gateFailures.map(String)
    : gatesRaw.filter((g) => !g.passed).map((g) => String(g.reason ?? g.id ?? "Gate failed"));

  let components: ScoreComponent[] = [];
  if (Array.isArray(raw.components)) {
    components = raw.components as ScoreComponent[];
  } else if (raw.components && typeof raw.components === "object") {
    const compMap = raw.components as Record<string, number>;
    const weightsMap = ((raw.weights ?? {}) as Record<string, number>);
    const explanations = Array.isArray(raw.explanations) ? raw.explanations.map(String) : [];
    const keys: ScoreComponent["key"][] = ["impact", "feasibility", "equity", "environment", "support"];
    components = keys.map((key, idx) => {
      const score = Number(compMap[key] ?? 0);
      const weight = Number(weightsMap[key] ?? 0);
      return {
        key,
        label: COMPONENT_LABELS[key],
        score,
        weight,
        weightedContribution: Math.round(score * weight * 10) / 10,
        explanation: explanations[idx] ?? `${COMPONENT_LABELS[key]}: ${score}/100`,
        assumption: COMPONENT_ASSUMPTIONS[key],
      };
    });
  }

  return {
    planId: String(raw.planId ?? planId),
    totalScore: Number(raw.totalScore ?? raw.total_score ?? 0),
    gatesPassed: Boolean(raw.gatesPassed ?? raw.submittable ?? gateFailures.length === 0),
    gateFailures,
    components,
  };
}

export function adaptPlanRecord(raw: JsonObj): PlanRecord {
  const scoreCard = (raw.score_card ?? {}) as JsonObj;
  return {
    id: String(raw.id ?? ""),
    wardId: String(raw.wardId ?? raw.ward_id ?? ""),
    title: String(raw.title ?? ""),
    budgetPool: (raw.budgetPool ?? raw.budget_pool ?? "municipal") as "municipal" | "csr",
    placements: toFrontendPlacements(raw.placements),
    status: String(raw.status ?? "draft") as PlanStatus,
    totalCostInr: Number(raw.totalCostInr ?? raw.total_cost_inr ?? 0),
    estimatedDays: Number(raw.estimatedDays ?? scoreCard.estimated_days ?? 0),
    updatedAt: String(raw.updatedAt ?? raw.updated_at ?? new Date().toISOString()),
  };
}

export function adaptPlanInput(raw: JsonObj): PlanInput {
  return {
    wardId: String(raw.wardId ?? raw.ward_id ?? "ward-01"),
    title: String(raw.title ?? "Forked Plan"),
    budgetPool: (raw.budgetPool ?? raw.budget_pool ?? "municipal") as "municipal" | "csr",
    placements: toFrontendPlacements(raw.placements),
  };
}

export function adaptLeaderboard(raw: unknown): LeaderboardEntry[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as JsonObj)?.plans)
      ? ((raw as JsonObj).plans as unknown[])
      : [];
  return list.map((item) => {
    const p = item as JsonObj;
    const planId = String(p.planId ?? p.id ?? "");
    const scoreRaw = (p.scoreCard ?? p.score_card ?? {}) as JsonObj;
    const simRaw = (p.simulation ?? p) as JsonObj;
    return {
      planId,
      wardId: String(p.wardId ?? p.ward_id ?? ""),
      title: String(p.title ?? ""),
      authorName: String(p.authorName ?? p.author_name ?? "Resident"),
      budgetPool: (p.budgetPool ?? p.budget_pool ?? "municipal") as "municipal" | "csr",
      totalCostInr: Number(p.totalCostInr ?? p.total_cost_inr ?? 0),
      supportVotes: Number(p.supportVotes ?? p.support_votes ?? 0),
      status: String(p.status ?? "draft") as PlanStatus,
      placements: toFrontendPlacements(p.placements),
      scoreCard: adaptScoreCard(planId, scoreRaw),
      indicators: adaptSimIndicators(simRaw),
    };
  });
}

export function adaptDecisionLogEntry(raw: JsonObj): DecisionLogEntry {
  return {
    id: String(raw.id ?? ""),
    planId: String(raw.planId ?? raw.plan_id ?? ""),
    planTitle: String(raw.planTitle ?? raw.plan_title ?? raw.plan_id ?? ""),
    wardId: String(raw.wardId ?? raw.ward_id ?? ""),
    action: toFrontendDecisionAction(String(raw.action ?? "deferred")),
    reason: String(raw.reason ?? ""),
    planScore: Number(raw.planScore ?? raw.score_snapshot ?? 0),
    officerName: String(raw.officerName ?? raw.officer ?? "Municipal Officer"),
    createdAt: String(raw.createdAt ?? raw.timestamp ?? raw.created_at ?? new Date().toISOString()),
  };
}

export function adaptOptimizationComparison(raw: JsonObj): OptimizationComparisonResponse {
  const scenObj = (raw.scenarios && !Array.isArray(raw.scenarios)
    ? raw.scenarios
    : {}) as Record<string, JsonObj>;
  const keys: OptimizationScenarioKey[] = ["A_popularity", "B_need", "C_balanced"];

  const scenarios: OptimizationScenarioResult[] = Array.isArray(raw.scenarios)
    ? (raw.scenarios as OptimizationScenarioResult[])
    : keys.map((key) => {
        const s = (scenObj[key] ?? {}) as JsonObj;
        const selectedRaw = Array.isArray(s.selected_plans) ? (s.selected_plans as JsonObj[]) : [];
        const selectedPlans = selectedRaw.map((p) => ({
          planId: String(p.planId ?? p.id ?? ""),
          wardId: String(p.wardId ?? p.ward_id ?? ""),
          title: String(p.title ?? ""),
          costInr: Number(p.costInr ?? p.total_cost_inr ?? 0),
          planScore: Number(p.planScore ?? p.total_score ?? 0),
          supportVotes: Number(p.supportVotes ?? p.support_votes ?? 0),
        }));
        const wardSet = new Set(selectedPlans.map((p) => p.wardId));
        const avgScore =
          selectedPlans.length > 0
            ? Math.round(
                (selectedPlans.reduce((sum, p) => sum + p.planScore, 0) / selectedPlans.length) * 10,
              ) / 10
            : 0;
        return {
          key,
          label: SCENARIO_META[key].label,
          objectiveSummary: SCENARIO_META[key].summary,
          totalCostInr: Number(s.total_cost_inr ?? 0),
          wardsCovered: wardSet.size,
          householdsHelped: selectedPlans.length * 140,
          averagePlanScore: avgScore,
          selectedPlans,
        };
      });

  const balanced = scenObj.C_balanced as JsonObj | undefined;
  const infeas = balanced?.infeasibility_report as JsonObj | null | undefined;
  const feasible = raw.feasible !== undefined ? Boolean(raw.feasible) : balanced?.status !== "infeasible";

  return {
    feasible,
    budgetInr: Number(raw.budgetInr ?? raw.budget_inr ?? 0),
    minHighNeedWards: Number(raw.minHighNeedWards ?? raw.min_high_need_wards ?? 2),
    infeasibilityReason:
      typeof raw.infeasibilityReason === "string"
        ? raw.infeasibilityReason
        : typeof infeas?.conflicting_constraint === "string"
          ? infeas.conflicting_constraint
          : undefined,
    tradeoffExplanation: String(raw.tradeoffExplanation ?? raw.explanation ?? ""),
    scenarios,
  };
}

export function adaptFairnessAudit(
  raw: JsonObj,
  wardsRaw: unknown,
  fallbackBudgetInr: number,
): FairnessAuditResponse {
  const boundsMap = adaptWardBoundsMap(wardsRaw);
  const warningsRaw = Array.isArray(raw.warnings) ? raw.warnings : [];
  const warnings = warningsRaw.map((w) =>
    typeof w === "string" ? w : String((w as JsonObj).message ?? ""),
  );
  const wardsList = Array.isArray(raw.wards) ? (raw.wards as JsonObj[]) : [];

  return {
    budgetInr: Number(raw.budgetInr ?? raw.budget_inr ?? fallbackBudgetInr),
    giniCoverage: Number(raw.giniCoverage ?? raw.gini_coverage ?? 0),
    top2SpendSharePercent:
      raw.top2SpendSharePercent !== undefined
        ? Number(raw.top2SpendSharePercent)
        : Math.round(Number(raw.top2_spend_share ?? 0) * 1000) / 10,
    unfundedHighNeedWards: Array.isArray(raw.unfundedHighNeedWards ?? raw.unfunded_high_need_wards)
      ? ((raw.unfundedHighNeedWards ?? raw.unfunded_high_need_wards) as unknown[]).map(String)
      : [],
    warnings,
    wards: wardsList.map((w) => {
      const wardId = String(w.wardId ?? w.ward_id ?? "");
      const funded = Boolean(w.funded ?? Number(w.spend_inr ?? 0) > 0);
      return {
        wardId,
        code: String(w.code ?? wardId.replace("ward-", "W")),
        name: String(w.name ?? w.ward_name ?? wardId),
        needIndex: Number(w.needIndex ?? w.need_index ?? 0),
        fundedSpendInr: Number(w.fundedSpendInr ?? w.spend_inr ?? 0),
        needCoverageRatio: Number(w.needCoverageRatio ?? w.need_coverage_ratio ?? 0),
        totalPlansCount: Number(w.totalPlansCount ?? 1),
        selectedPlansCount: Number(w.selectedPlansCount ?? (funded ? 1 : 0)),
        bounds:
          (w.bounds as FairnessAuditResponse["wards"][number]["bounds"]) ??
          boundsMap.get(wardId) ?? { south: 13.04, north: 13.05, west: 80.22, east: 80.23 },
      };
    }),
  };
}

export function adaptWallet(raw: JsonObj): EndorsementWallet {
  const totalCredits = Number(raw.totalCredits ?? raw.total_credits ?? 100);
  const remainingCredits = Number(raw.remainingCredits ?? raw.credits_remaining ?? raw.remaining_credits ?? totalCredits);
  const perPlanVoteCap = Number(raw.perPlanVoteCap ?? raw.per_plan_vote_cap ?? 5);
  const votesByPlan = (raw.votesByPlan ?? raw.votes_by_plan ?? {}) as Record<string, number>;
  return { totalCredits, remainingCredits, perPlanVoteCap, votesByPlan };
}

export function adaptComment(raw: JsonObj): PlanComment {
  const lang = String(raw.language ?? "en");
  return {
    id: String(raw.id ?? ""),
    planId: String(raw.planId ?? raw.plan_id ?? ""),
    authorName: String(raw.authorName ?? raw.author_name ?? "Resident"),
    language: lang === "ta" ? "ta" : "en",
    body: String(raw.body ?? raw.text ?? ""),
    createdAt: String(raw.createdAt ?? raw.created_at ?? new Date().toISOString()),
  };
}

export function adaptSmsRecord(raw: JsonObj): SmsSimulationRecord {
  return {
    id: String(raw.id ?? ""),
    phoneMasked: String(raw.phoneMasked ?? raw.phone_masked ?? "****"),
    command: String(raw.command ?? raw.incoming ?? ""),
    reply: String(raw.reply ?? ""),
    isSimulated: true,
    createdAt: String(raw.createdAt ?? raw.timestamp ?? raw.created_at ?? new Date().toISOString()),
  };
}

export function adaptCouncilRecommendation(raw: JsonObj): CouncilRecommendation {
  return {
    id: String(raw.id ?? ""),
    planId: String(raw.planId ?? raw.plan_id ?? ""),
    planTitle: String(raw.planTitle ?? raw.plan_title ?? raw.plan_id ?? ""),
    wardId: String(raw.wardId ?? raw.ward_id ?? ""),
    recommendation: String(raw.recommendation ?? raw.stance ?? ""),
    climateLensNotes: String(raw.climateLensNotes ?? raw.climate_rationale ?? ""),
    submittedBy: String(raw.submittedBy ?? raw.submitted_by ?? "Youth Council"),
    createdAt: String(raw.createdAt ?? raw.created_at ?? new Date().toISOString()),
    municipalResponse:
      typeof raw.municipalResponse === "string"
        ? raw.municipalResponse
        : typeof raw.municipal_response_text === "string"
          ? raw.municipal_response_text
          : undefined,
    respondedBy:
      typeof raw.respondedBy === "string"
        ? raw.respondedBy
        : typeof raw.responded_by === "string"
          ? raw.responded_by
          : undefined,
    respondedAt:
      typeof raw.respondedAt === "string"
        ? raw.respondedAt
        : typeof raw.responded_at === "string"
          ? raw.responded_at
          : undefined,
  };
}

export function adaptTrackedProject(raw: JsonObj): TrackedProject {
  const outcomes = (raw.outcomes ?? raw.outcome_labels ?? {}) as JsonObj;
  const milestonesRaw = Array.isArray(raw.milestones) ? (raw.milestones as JsonObj[]) : [];
  const milestones: ProjectMilestone[] = milestonesRaw.map((m) => ({
    id: String(m.id ?? ""),
    title: String(m.title ?? m.name ?? ""),
    status: (m.status ?? "pending") as ProjectMilestone["status"],
    targetDate: String(m.targetDate ?? "TBD"),
  }));
  return {
    id: String(raw.id ?? raw.plan_id ?? ""),
    planId: String(raw.planId ?? raw.plan_id ?? ""),
    title: String(raw.title ?? ""),
    wardId: String(raw.wardId ?? raw.ward_id ?? ""),
    status: (raw.status ?? "approved") as TrackedProject["status"],
    plannedSpendInr: Number(raw.plannedSpendInr ?? raw.planned_budget_inr ?? 0),
    actualSpendInr: Number(raw.actualSpendInr ?? raw.actual_spend_inr ?? 0),
    milestones,
    outcomes: {
      estimated: String(outcomes.estimated ?? "Simulated estimate"),
      planned: String(outcomes.planned ?? "Planned target"),
      verified: String(outcomes.verified ?? "Pending field verification"),
    },
  };
}

export function adaptNotification(raw: JsonObj): AppNotification {
  return {
    id: String(raw.id ?? ""),
    title: String(raw.title ?? "Civic-Balance Update"),
    body: String(raw.body ?? raw.message ?? ""),
    read: Boolean(raw.read ?? false),
    createdAt: String(raw.createdAt ?? raw.created_at ?? new Date().toISOString()),
  };
}
