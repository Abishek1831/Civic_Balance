# CIVIC-BALANCE · WARDWISE

**Community Builder** — Team GoodFellas (`HED8-THK-04`, Track: RE:THINK, RE:IMAGINE 2026)

Residents design their own ward in a game-style interface. A deterministic community simulation tests every plan, a transparent 0–100 score ranks it, the **WARDWISE** OR-Tools optimizer picks the best portfolio across wards under fairness constraints, and the municipality approves with mandatory written reasons recorded in an append-only decision log.

> **Demo data note:** All ward geometries, populations, costs, and SMS/BHASHINI integrations are clearly labelled **synthetic/simulated**. Real in the prototype: simulation engine, scoring engine, OR-Tools optimizer, quadratic voting ledger, approval workflow, and append-only decision log.

## Running the full stack

The application uses Next.js and FastAPI with PostgreSQL and PostGIS. Live mode reads wards, plans and accounts from the database. The local frontend also supports a standalone mock mode.

Use `docker compose up --build` for the local API and database. In a separate terminal, install the frontend with `pnpm --dir frontend install --frozen-lockfile`. Set `NEXT_PUBLIC_API_MODE=live` and `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` before running `pnpm --dir frontend dev`. Use the local seeded accounts described in [the testing guide](docs/testing.md).

## Deployment

Deploy `main` using the [Render Blueprint](render.yaml) and [Render guide](docs/render-deployment.md). For an existing service, switch the linked branch in its settings and retain its database and signing configuration. Verify `/ready` reports a connected database and PostGIS before routing frontend traffic. Keep production seeding disabled (`ALLOW_DEMO_SEED=false`).

Set the frontend project root to `frontend`, install with `pnpm install --frozen-lockfile` and build with `pnpm build`. Set `NEXT_PUBLIC_API_MODE=live` and `NEXT_PUBLIC_API_BASE_URL` to the HTTPS origin of the Render service at build time. Add the exact frontend origin to Render's `CORS_ORIGINS`. Keep the database connection string and signing key on the backend.

### Pre-Demo Checklist
- Confirm `GET https://<render-url>/health` and `GET https://<render-url>/ready` both return `200 OK`.
- Open the Vercel URL once 1–2 minutes before presenting to avoid Render free-tier cold start delay.
- Walk through the recommended flow in the [Judge Demo Guide](docs/judge-demo-guide.md).

The database-backed GIS adapter currently serves synthetic wards. The Ward 174 elevation dataset is available for future integration.

## Verification

Run `python -m pytest` from `backend` with the development requirements installed. Use a local PostGIS instance for database-specific tests. Run `pnpm --dir frontend build` to check the production frontend. For the live browser test, use the local stack with `LIVE_STACK=1` and `DEMO_USER_PASSWORD` set to the local seed password.
