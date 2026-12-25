# Judge Demo Guide — CIVIC-BALANCE · WARDWISE

**Team GoodFellas** (`HED8-THK-04`, Track: RE:THINK, RE:IMAGINE 2026)

A concise walkthrough for presenting the live platform in 3–5 minutes.

## 1. The Problem
Traditional participatory budgeting often either ignores resident input or funds the loudest neighborhoods. **Civic-Balance** pairs game-style ward design with deterministic simulations, transparent scoring, fairness-constrained optimization, and an append-only public decision log.

## 2. Four Roles in the Platform
| Role | Primary Actions |
|---|---|
| **Resident** | Designs ward plans on the spatial grid, runs Storm Tests, submits plans, casts quadratic votes (`n²` credits), comments in English or Tamil |
| **Youth Council** | Reviews shortlisted plans through a long-term climate lens and records recommendations |
| **Policy & GIS Analyst** | Runs the Google OR-Tools CP-SAT optimizer (Scenarios A/B/C) and inspects the Fairness Audit |
| **Municipal Officer** | Approves, rejects, or defers plans with mandatory written reasons, responds to Youth Council, tracks milestones |

## 3. Recommended Live Demo Flow
1. **Landing Page (`/`)**: Introduce the problem and show the end-to-end resident-to-approval workflow.
2. **Resident Builder (`/builder`)**: Select a ward, place storm drains / bio-swales / rainwater tanks, and run validation + Storm Test.
3. **Leaderboard (`/leaderboard`)**: Sort by **Score**, **Cost**, and **Support** to highlight how the 10% support cap prevents raw popularity from overriding urgent need.
4. **Quadratic Voting & Comments (`/plans/[id]`)**: Cast votes to demonstrate `n²` voice credit cost and post a bilingual (English / தமிழ்) comment.
5. **WARDWISE Optimizer (`/optimizer`)**: Compare **Scenario A (Popularity)**, **Scenario B (Need Only)**, and **Scenario C (Balanced WARDWISE)**.
6. **Fairness Audit (`/fairness`)**: Show Gini coverage, top-2 spend share, and unfunded high-need ward warnings.
7. **Youth Council & SMS Simulator (`/youth-council`, `/sms-simulator`)**: Show intergenerational climate review and offline SMS participation (`SIMULATED`).
8. **Decision Log & Tracking (`/municipal`, `/decisions`, `/tracking`)**: Show mandatory written reasons and separation of **estimated**, **planned**, and **verified** outcomes.

## 4. Transparent Scoring Rubric (0–100)
| Component | Weight | Purpose |
|---|---|---|
| Impact | 35% | Flood, water, waste, heat, lighting, and access gains weighted by ward need |
| Feasibility | 25% | Budget headroom, build time vs. crew capacity, maintenance burden, dependencies |
| Equity | 20% | Reach into underserved areas (service access only) |
| Environment | 10% | Water conserved, canopy added, waste diverted, future flood attenuation |
| Community Support | 10% (capped) | Quadratic resident endorsements (cannot override urgent documented need) |

## 5. Real vs. Simulated
- **Real in software:** D8 flood & water-balance simulation, 5-component rubric scorer + hard gates, Google OR-Tools CP-SAT optimizer, quadratic voting ledger, Argon2 JWT RBAC auth, PostgreSQL/PostGIS + RLS migrations, append-only decision log.
- **Synthetic / simulated:** Demo ward datasets, SMS gateway replies (labeled `[SIMULATED]`), and local keyword theme classifier fallback.
