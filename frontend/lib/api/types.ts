export type UserRole = "resident" | "municipal" | "analyst" | "youth_council";

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  wardId?: string;
}

export interface AuthSession {
  accessToken: string;
  tokenType: "bearer";
  user: User;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
  role: UserRole;
  wardId?: string;
}

export interface WardSummary {
  id: string;
  code: string;
  name: string;
  primaryIssue: string;
  households: number;
  population: number;
  municipalBudgetInr: number;
  csrPoolInr: number;
  needIndex: number;
  isSynthetic: boolean;
}

export interface WardTwinGrid {
  wardId: string;
  tileSizeMeters: number;
  width: number;
  height: number;
  isSynthetic: boolean;
  geoBounds?: {
    north: number;
    south: number;
    east: number;
    west: number;
  };
  layers: {
    elevation: number[][];
    landUse: string[][];
    population: number[][];
    ownership: ("public" | "private")[][];
    existingAssets: string[][];
  };
}

export interface InterventionCatalogueItem {
  id: string;
  name: string;
  nameTa: string;
  category: "flood" | "water" | "waste" | "green" | "green_heat" | "lighting" | "access";
  costInr: number;
  buildTimeDays: number;
  effectRadiusMeters: number;
  capacity: number;
  placementRules: {
    publicLandOnly: boolean;
    maxSlopePercent: number;
    minDistanceMeters: number;
    disallowOnBuildingsOrRoads: boolean;
  };
}

export interface PlanPlacement {
  interventionId: string;
  x: number;
  y: number;
}

export interface PlanInput {
  wardId: string;
  title: string;
  budgetPool: "municipal" | "csr";
  placements: PlanPlacement[];
}

export interface PlacementValidationItem {
  x: number;
  y: number;
  interventionId: string;
  valid: boolean;
  reason: string;
}

export interface PlanValidationResult {
  valid: boolean;
  totalCostInr: number;
  budgetLimitInr: number;
  gateFailures: string[];
  placementResults: PlacementValidationItem[];
}

export interface PlanRecord {
  id: string;
  wardId: string;
  title: string;
  budgetPool: "municipal" | "csr";
  placements: PlanPlacement[];
  status: PlanStatus;
  totalCostInr: number;
  estimatedDays: number;
  updatedAt: string;
}

export type PlanStatus =
  | "draft"
  | "submitted"
  | "under_review"
  | "verified"
  | "selected"
  | "approved"
  | "in_progress"
  | "completed"
  | "deferred"
  | "rejected";

export interface SimResult {
  planId: string;
  isSimulatedEstimate: true;
  indicators: {
    householdsFloodedBefore: number;
    householdsFloodedAfter: number;
    waterShortageDaysBefore: number;
    waterShortageDaysAfter: number;
    wasteCoveragePercentBefore: number;
    wasteCoveragePercentAfter: number;
    canopyPercentBefore: number;
    canopyPercentAfter: number;
    roadLitPercentBefore: number;
    roadLitPercentAfter: number;
  };
  waterDepthFrames: number[][][];
}

export interface ScoreComponent {
  key: "impact" | "feasibility" | "equity" | "environment" | "support";
  label: string;
  score: number;
  weight: number;
  weightedContribution: number;
  explanation: string;
  assumption: string;
}

export interface ScoreCard {
  planId: string;
  totalScore: number;
  gatesPassed: boolean;
  gateFailures: string[];
  components: ScoreComponent[];
}

export type LeaderboardSortKey = "score" | "cost" | "support";

export interface LeaderboardEntry {
  planId: string;
  wardId: string;
  title: string;
  authorName: string;
  budgetPool: "municipal" | "csr";
  totalCostInr: number;
  supportVotes: number;
  status: PlanStatus;
  placements: PlanPlacement[];
  scoreCard: ScoreCard;
  indicators: SimResult["indicators"];
}

export type DecisionAction = "approved" | "rejected" | "deferred";

export interface DecisionLogEntry {
  id: string;
  planId: string;
  planTitle: string;
  wardId: string;
  action: DecisionAction;
  reason: string;
  planScore: number;
  officerName: string;
  createdAt: string;
}

export type OptimizationScenarioKey = "A_popularity" | "B_need" | "C_balanced";

export interface OptimizationRunRequest {
  budgetInr: number;
  minHighNeedWards: number;
}

export interface OptimizationScenarioResult {
  key: OptimizationScenarioKey;
  label: string;
  objectiveSummary: string;
  totalCostInr: number;
  wardsCovered: number;
  householdsHelped: number;
  averagePlanScore: number;
  selectedPlans: {
    planId: string;
    wardId: string;
    title: string;
    costInr: number;
    planScore: number;
    supportVotes: number;
  }[];
}

export interface OptimizationComparisonResponse {
  feasible: boolean;
  budgetInr: number;
  minHighNeedWards: number;
  infeasibilityReason?: string;
  tradeoffExplanation: string;
  scenarios: OptimizationScenarioResult[];
}

export interface FairnessWardMetric {
  wardId: string;
  code: string;
  name: string;
  needIndex: number;
  fundedSpendInr: number;
  needCoverageRatio: number;
  totalPlansCount: number;
  selectedPlansCount: number;
  bounds: {
    south: number;
    north: number;
    west: number;
    east: number;
  };
}

export interface FairnessAuditResponse {
  budgetInr: number;
  giniCoverage: number;
  top2SpendSharePercent: number;
  unfundedHighNeedWards: string[];
  warnings: string[];
  wards: FairnessWardMetric[];
}

export interface EndorsementWallet {
  totalCredits: number;
  remainingCredits: number;
  perPlanVoteCap: number;
  votesByPlan: Record<string, number>;
}

export interface PlanComment {
  id: string;
  planId: string;
  authorName: string;
  language: "en" | "ta";
  body: string;
  createdAt: string;
}

export interface SmsSimulationRecord {
  id: string;
  phoneMasked: string;
  command: string;
  reply: string;
  isSimulated: true;
  createdAt: string;
}

export interface CouncilRecommendation {
  id: string;
  planId: string;
  planTitle: string;
  wardId: string;
  recommendation: string;
  climateLensNotes: string;
  submittedBy: string;
  createdAt: string;
  municipalResponse?: string;
  respondedBy?: string;
  respondedAt?: string;
}

export interface ProjectMilestone {
  id: string;
  title: string;
  status: "completed" | "in_progress" | "pending";
  targetDate: string;
}

export interface TrackedProject {
  id: string;
  planId: string;
  title: string;
  wardId: string;
  status: "approved" | "in_progress" | "completed";
  plannedSpendInr: number;
  actualSpendInr: number;
  milestones: ProjectMilestone[];
  outcomes: {
    estimated: string;
    planned: string;
    verified: string;
  };
}

export interface AppNotification {
  id: string;
  title: string;
  body: string;
  read: boolean;
  createdAt: string;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}
