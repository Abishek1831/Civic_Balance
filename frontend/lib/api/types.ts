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
  isSynthetic: true;
}

export interface WardTwinGrid {
  wardId: string;
  tileSizeMeters: number;
  width: number;
  height: number;
  isSynthetic: true;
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
  category: "flood" | "water" | "waste" | "green" | "lighting" | "access";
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

export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}
