# UAT Checklist & Edge-Case Test Sheet

## Per-Role Acceptance Checks
- **Resident (`resident`):** Can build/validate/simulate/score plans, endorse with quadratic credits, comment in Tamil/English, simulate SMS commands, view decision log. Receives `403` on municipal approval and optimization mutation endpoints.
- **Youth Council (`youth_council`):** Can submit long-term climate recommendations on shortlisted plans. Receives `403` on final municipal approvals.
- **Analyst (`analyst`):** Can run Scenarios A/B/C, what-if budget slider, fairness audit, and CSV exports.
- **Municipal Officer (`municipal`):** Can approve, reject, or defer plans (mandatory non-empty reason), respond on record to Youth Council recommendations, and update project milestones.

## Edge Cases Covered by Automated Tests
| Edge Case | Expected Behavior | Test File |
|---|---|---|
| Budget too low for high-need floor | Returns `status: "infeasible"` with named conflicting constraint & suggestion | `test_optimizer.py` |
| Empty plan | Runs cleanly with zero flood reduction & low impact score | `test_simulation.py` |
| Illegal placement (building/private/steep) | Rejected by validator with explicit human-readable reason | `test_gis_and_fairness.py` |
| Missing dependency (`composting_unit` without `waste_point`) | Hard gate fails, submission blocked | `test_scoring.py` |
| Adding a storm drain | Never increases peak water depth anywhere (monotonicity) | `test_simulation.py` |
| Quadratic credit overflow / >5 votes per plan | Rejected with HTTP `400` | `test_api_and_auth.py` |
| Missing approval reason | Rejected with HTTP `400`/`422` | `test_api_and_auth.py` |
| Resident calling municipal endpoint | Rejected with HTTP `403` | `test_api_and_auth.py` |
| Tamil-only comment input | Preserved UTF-8, classified cleanly by rule-based fallback | `test_api_and_auth.py` |
