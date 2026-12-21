import { buildMockScoreCard, buildMockSimResult } from "./simFixtures";
import type { LeaderboardEntry, PlanInput } from "./types";

function makeEntry(
  planId: string,
  authorName: string,
  supportVotes: number,
  input: PlanInput,
  totalCostInr: number,
): LeaderboardEntry {
  const sim = buildMockSimResult(planId, input);
  const scoreCard = buildMockScoreCard(planId, input, sim);
  return {
    planId,
    wardId: input.wardId,
    title: input.title,
    authorName,
    budgetPool: input.budgetPool,
    totalCostInr,
    supportVotes,
    status: "submitted",
    placements: input.placements,
    scoreCard,
    indicators: sim.indicators,
  };
}

export const SYNTHETIC_LEADERBOARD: LeaderboardEntry[] = [
  makeEntry(
    "plan-w01-drainage",
    "Ward 01 Flood Watch",
    60,
    {
      wardId: "ward-01",
      title: "Drainage First + Bio-Swale",
      budgetPool: "municipal",
      placements: [
        { interventionId: "storm-drain", x: 8, y: 7 },
        { interventionId: "bio-swale", x: 9, y: 7 },
        { interventionId: "rainwater-tank", x: 10, y: 7 },
        { interventionId: "percolation-pit", x: 11, y: 8 },
      ],
    },
    545000,
  ),
  makeEntry(
    "plan-w01-roadpark",
    "Market Street Association",
    95,
    {
      wardId: "ward-01",
      title: "Road Repair & Pocket Park",
      budgetPool: "municipal",
      placements: [
        { interventionId: "road-repair", x: 6, y: 5 },
        { interventionId: "tree-cluster", x: 14, y: 9 },
        { interventionId: "streetlight", x: 8, y: 5 },
      ],
    },
    260000,
  ),
  makeEntry(
    "plan-w01-combo",
    "Youth Climate Collective",
    42,
    {
      wardId: "ward-01",
      title: "Lowland Retention & Lighting",
      budgetPool: "municipal",
      placements: [
        { interventionId: "storm-drain", x: 10, y: 8 },
        { interventionId: "waste-point", x: 7, y: 7 },
        { interventionId: "streetlight", x: 7, y: 8 },
      ],
    },
    340000,
  ),
  makeEntry(
    "plan-w02-canopy",
    "Ward 02 Greening Group",
    58,
    {
      wardId: "ward-02",
      title: "Shade Canopy & Cool Walkways",
      budgetPool: "municipal",
      placements: [
        { interventionId: "tree-cluster", x: 8, y: 7 },
        { interventionId: "tree-cluster", x: 10, y: 8 },
        { interventionId: "footpath", x: 7, y: 6 },
      ],
    },
    185000,
  ),
  makeEntry(
    "plan-w03-water",
    "Dry Ridge Residents",
    74,
    {
      wardId: "ward-03",
      title: "Rainwater Storage & Recharge",
      budgetPool: "municipal",
      placements: [
        { interventionId: "rainwater-tank", x: 8, y: 7 },
        { interventionId: "rainwater-tank", x: 10, y: 7 },
        { interventionId: "percolation-pit", x: 9, y: 8 },
      ],
    },
    365000,
  ),
];
