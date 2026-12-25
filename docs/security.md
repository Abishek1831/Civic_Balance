# Security Architecture & Known Limitations

## Implemented Controls

1. **Password Storage**: Argon2id hashing via `pwdlib[argon2]`. Plaintext passwords are never logged, returned, or stored.
2. **JWT Access & Refresh Tokens**:
   - Signed with HS256 using `JWT_SECRET_KEY` (production startup rejects secrets `< 32` chars or containing `change-me`).
   - Strict `type` claim check (`access` vs `refresh`) prevents using a refresh token as a bearer access token.
   - Expiration (`exp`), issued-at (`iat`), and unique token ID (`jti`) are required on every decode.
   - **Refresh token rotation & reuse detection**: Refresh tokens are stored hashed (SHA-256) in `refresh_tokens`. Replaying a rotated token revokes the entire token `family_id` immediately (`401 REFRESH_TOKEN_REUSED`).
3. **RBAC & Anti-Privilege-Escalation**:
   - Roles: `resident`, `municipal`, `analyst`, `youth_council`.
   - Public registration strictly assigns `resident`. Requesting any other role returns `403 PRIVILEGED_ROLE_FORBIDDEN`.
   - All privileged endpoints use server-side `require_roles(...)` dependencies.
4. **IDOR & Integrity Protection**:
   - Private/draft plans, notifications, and comments enforce ownership checks server-side.
   - Plan costs, build times, hard gates, simulation outputs, scores, and quadratic vote costs (`votes²`) are **always calculated server-side** — client-submitted costs/scores are ignored.
   - Submitted plans are immutable (`409 PLAN_IMMUTABLE`).
5. **Append-Only Auditability**:
   - `decision_logs` and `voice_credit_transactions` reject mutation at both ORM event level and PostgreSQL trigger level.
   - Public `GET /api/decision-log` returns only public-safe fields (no email addresses or phone numbers).
6. **Operational Security**:
   - SlowAPI rate limiting on auth, expensive simulation/scoring endpoints, and general endpoints.
   - Environment-driven CORS (wildcard `*` rejected in production).
   - Security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`).
   - Correlation ID (`X-Request-ID`) propagated in JSON logs and error responses without leaking internal tracebacks.
   - Production startup guard refuses `ALLOW_DEMO_SEED=true`.

## Honest Prototype Limitations

1. **Identity Verification & Sybil Resistance**: Accounts use email/password registration without Aadhaar/eKYC, SMS OTP, or municipal voter-roll verification. While single-account voting is strongly protected (credit cap, per-plan cap, idempotency, row locks), **one person creating multiple email accounts (Sybil attack) is not prevented in this prototype**.
2. **SMS Simulator**: `POST /api/sms/simulate` is a software simulator only. It performs no telecom carrier, TRAI, or IVR integration.
3. **Youth Council Legal Authority**: The mandatory municipal response rule is enforced by software workflow as a *policy proposal prototype*; real legal binding authority requires municipal charter reform.
4. **In-Memory Rate Limiter**: SlowAPI uses in-memory storage by default; multi-replica production deployments should configure Redis storage (`storage_uri`).
5. **Synthetic Data**: All wards, grids, budgets, plans, and baseline indicators are synthetic (`isSynthetic: true`).
