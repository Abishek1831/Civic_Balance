import type { AuthSession, UserRole, WardSummary } from "./types";

export const SYNTHETIC_WARDS: WardSummary[] = [
  {
    id: "ward-01",
    code: "W01",
    name: "Ward 01 · Lowland Basin",
    primaryIssue: "Frequent monsoon flooding",
    households: 1420,
    population: 5680,
    municipalBudgetInr: 1200000,
    csrPoolInr: 300000,
    needIndex: 0.89,
    isSynthetic: true,
  },
  {
    id: "ward-02",
    code: "W02",
    name: "Ward 02 · Heat Island Core",
    primaryIssue: "Low tree canopy and heat stress",
    households: 1180,
    population: 4720,
    municipalBudgetInr: 950000,
    csrPoolInr: 250000,
    needIndex: 0.76,
    isSynthetic: true,
  },
  {
    id: "ward-03",
    code: "W03",
    name: "Ward 03 · Dry Ridge",
    primaryIssue: "Seasonal water scarcity",
    households: 1310,
    population: 5240,
    municipalBudgetInr: 1050000,
    csrPoolInr: 250000,
    needIndex: 0.82,
    isSynthetic: true,
  },
  {
    id: "ward-04",
    code: "W04",
    name: "Ward 04 · Market Corridor",
    primaryIssue: "High road and park demand",
    households: 980,
    population: 3920,
    municipalBudgetInr: 900000,
    csrPoolInr: 150000,
    needIndex: 0.48,
    isSynthetic: true,
  },
  {
    id: "ward-05",
    code: "W174",
    name: "Ward 174 · Adyar–Guindy (Chennai)",
    primaryIssue: "Adyar lowland drainage, canopy & street lighting",
    households: 9600,
    population: 38400,
    municipalBudgetInr: 900000,
    csrPoolInr: 250000,
    needIndex: 0.94,
    isSynthetic: false,
  },
];

export const DEMO_USERS: Record<
  UserRole,
  { id: string; name: string; email: string; role: UserRole; wardId?: string }
> = {
  resident: {
    id: "user-res-01",
    name: "Anitha K.",
    email: "resident@wardwise.local",
    role: "resident",
    wardId: "ward-01",
  },
  municipal: {
    id: "user-mun-01",
    name: "Commissioner R. Selvam",
    email: "municipal@wardwise.local",
    role: "municipal",
  },
  analyst: {
    id: "user-ana-01",
    name: "Priya M. (GIS & Policy)",
    email: "analyst@wardwise.local",
    role: "analyst",
  },
  youth_council: {
    id: "user-yfc-01",
    name: "Karthik S. (Youth Council)",
    email: "youth@wardwise.local",
    role: "youth_council",
    wardId: "ward-01",
  },
};

export function buildMockSession(role: UserRole, name?: string, email?: string): AuthSession {
  const base = DEMO_USERS[role];
  return {
    accessToken: `mock-jwt-${role}`,
    tokenType: "bearer",
    user: {
      ...base,
      name: name?.trim() || base.name,
      email: email?.trim() || base.email,
    },
  };
}
