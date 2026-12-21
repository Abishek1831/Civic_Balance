# Render Deployment Guide — CIVIC-BALANCE · WARDWISE Backend

This guide deploys the FastAPI backend to **Render (Free Tier)** backed by **Supabase PostgreSQL + PostGIS**. No paid resources are required.

> **Security invariants:**
> - Never commit `.env`, `DATABASE_URL`, or `JWT_SECRET_KEY`.
> - Keep `ENVIRONMENT=production` and `ALLOW_DEMO_SEED=false` in Render (the backend refuses to start if `ALLOW_DEMO_SEED=true`, `CORS_ORIGINS` contains `*`, or `JWT_SECRET_KEY` is shorter than 32 chars).
> - Migration `0002_enable_rls_lockdown` enables default-deny Row Level Security and revokes `anon`/`authenticated` privileges on all `public` tables, sequences, and functions so clients cannot bypass FastAPI authorization via the Supabase Data API.

## 1. Prerequisites

- GitHub repo `Abishek1831/Civic_Balance` with branch `feat/m2-backend` (or merged integration branch).
- Supabase project with **PostGIS** enabled (verified: `3.3.7` in `extensions` schema on `aws-0-eu-west-2.pooler.supabase.com:5432`).
- Supabase **Session Pooler** connection string (port `5432`, IPv4-compatible with Render free tier, supports Alembic DDL and prepared statements):
  ```text
  postgresql+psycopg://<USER>:<ENCODED_PASSWORD>@aws-0-eu-west-2.pooler.supabase.com:5432/postgres?sslmode=require
  ```
  *(Raw `postgresql://` or `postgres://` URLs are also normalized to `postgresql+psycopg://` automatically by `Settings.normalize_database_url`.)*

## 2. Deploy via Render Blueprint (`render.yaml`) — Recommended

1. Sign in to https://dashboard.render.com (free account).
2. Click **New → Blueprint**.
3. Connect GitHub and select **`Abishek1831/Civic_Balance`**, branch **`feat/m2-backend`** (switch to `main` or `dev` after team merge).
4. Render reads [`render.yaml`](../render.yaml) (`plan: free`, `runtime: docker`, `region: frankfurt` — nearest EU region to `eu-west-2` Supabase).
5. Fill in the two prompted secret/config env vars:
   - **`DATABASE_URL`**: your Supabase **Session Pooler** URI with `?sslmode=require`.
   - **`CORS_ORIGINS`**: exact comma-separated frontend origin(s), e.g. `https://your-frontend.vercel.app` (NO wildcard `*`, NO trailing slash).
   - `JWT_SECRET_KEY` is auto-generated securely by Render (`generateValue: true`).
6. Click **Apply**. Render builds `backend/Dockerfile` with repo root context, runs `alembic upgrade head` (idempotent), and boots:
   ```text
   uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
   ```

## 3. Manual Web Service Alternative (Without Blueprint)

- **Environment**: Docker
- **Branch**: `feat/m2-backend`
- **Dockerfile Path**: `./backend/Dockerfile`
- **Docker Build Context**: `.`
- **Plan**: Free
- **Health Check Path**: `/health`
- **Environment Variables**:
  - `ENVIRONMENT=production`
  - `DEBUG=false`
  - `ALLOW_DEMO_SEED=false`
  - `RATE_LIMIT_ENABLED=true`
  - `JWT_SECRET_KEY=<generate 48-byte random string via: python -c "import secrets; print(secrets.token_urlsafe(48))">`
  - `JWT_ALGORITHM=HS256`
  - `ACCESS_TOKEN_EXPIRE_MINUTES=30`
  - `REFRESH_TOKEN_EXPIRE_DAYS=7`
  - `DATABASE_URL=<Supabase Session Pooler URI with ?sslmode=require>`
  - `CORS_ORIGINS=<exact deployed frontend URL(s)>`

## 4. Verify Deployed Service

Replace `<RENDER_URL>` with your `https://wardwise-api.onrender.com` URL:

```bash
curl -fsS https://<RENDER_URL>/health
curl -fsS https://<RENDER_URL>/ready     # Expect: {"status":"ready","database":"connected","postgis":true,"error":null}
curl -fsS https://<RENDER_URL>/api/wards # Expect: 5 synthetic wards
```

Open `https://<RENDER_URL>/docs` in a browser to verify Swagger UI.

## 5. Free-Tier & Seed Notes

- **Cold starts**: Render Free Web Services sleep after ~15 minutes of inactivity; the first request may take 30–60 seconds to wake up.
- **No default-password demo accounts**: `ALLOW_DEMO_SEED=false` stays enforced in production. Create real accounts through `POST /api/auth/register` (assigns `resident`) and promote privileged municipal/analyst/youth_council accounts directly via an authorized admin SQL update.
- **Initial reference data**: `roles`, `wards`, `intervention_catalogue`, `budgets`, and `voting_rounds` (`FY26-R1`) are already seeded idempotently in Supabase without creating any demo users.
- **Destructive tests blocked**: `backend/tests/conftest.py` refuses to execute `TRUNCATE`/`downgrade` whenever `TEST_DATABASE_URL` points at `supabase.com`, `supabase.co`, or any non-local host.
- **Supabase Data API**: Keep RLS enabled with zero `anon`/`authenticated` policies; verify `GET /rest/v1/users` with the anon key returns empty/denied (`401`/`403`).
