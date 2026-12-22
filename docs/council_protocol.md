# Youth & Future Generations Council Protocol

## Composition & Mandate
- **Members:** Rotating youth representatives (ages 16–25) from each ward plus climate/sustainability observers.
- **Mandate:** Review shortlisted resident plans through a long-term climate lens (flood resilience, heat mitigation, groundwater recharge, and intergenerational equity).

## Mandatory-Response Rule (Enforced in Software)
1. Council members submit structured recommendations (`endorse`, `modify`, `flag_risk`) with long-term climate rationale on any shortlisted plan via `/api/council/recommendations`.
2. **Response SLA:** The municipal officer must record a written public response (`accepted`, `partially_accepted`, `declined`) within **7 calendar days** before closing the round.
3. Both the recommendation and the municipal response are written to the public record and linked to the append-only decision log.

## Citizen Jury Framework (Policy Document)
- Stratified random invitations across wards ensure non-vocal and low-access neighborhoods are represented.
- Community-hall mode enables shared-tablet / projector workshops with Tamil & English UI and `44px` touch targets.
- Outcomes track `estimated` (simulation), `planned` (approved target), and `verified` (post-implementation audit) separately.
