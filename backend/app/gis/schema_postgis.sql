-- CIVIC-BALANCE · WARDWISE PostGIS Spatial Schema (SRID 4326)
-- All demo ward geometries are SYNTHETIC.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS wards (
    id              VARCHAR(32) PRIMARY KEY,
    code            VARCHAR(16) NOT NULL UNIQUE,
    name            VARCHAR(128) NOT NULL,
    name_ta         VARCHAR(128),
    primary_issue   VARCHAR(48) NOT NULL,
    is_high_need    BOOLEAN NOT NULL DEFAULT FALSE,
    need_index      DOUBLE PRECISION NOT NULL CHECK (need_index >= 0 AND need_index <= 1),
    population      INTEGER NOT NULL CHECK (population > 0),
    households      INTEGER NOT NULL CHECK (households > 0),
    ward_budget_inr BIGINT NOT NULL CHECK (ward_budget_inr >= 0),
    csr_pool_inr    BIGINT NOT NULL DEFAULT 0 CHECK (csr_pool_inr >= 0),
    synthetic       BOOLEAN NOT NULL DEFAULT TRUE,
    geom            GEOMETRY(MultiPolygon, 4326) NOT NULL,
    CONSTRAINT chk_wards_valid_geom CHECK (ST_IsValid(geom))
);

CREATE INDEX IF NOT EXISTS idx_wards_geom_gist ON wards USING GIST (geom);

CREATE TABLE IF NOT EXISTS plan_placements (
    id              UUID PRIMARY KEY,
    plan_id         VARCHAR(64) NOT NULL,
    ward_id         VARCHAR(32) NOT NULL REFERENCES wards(id) ON DELETE CASCADE,
    intervention_id VARCHAR(48) NOT NULL,
    tile_x          INTEGER NOT NULL CHECK (tile_x >= 0),
    tile_y          INTEGER NOT NULL CHECK (tile_y >= 0),
    geom            GEOMETRY(Point, 4326) NOT NULL,
    CONSTRAINT chk_placements_valid_geom CHECK (ST_IsValid(geom))
);

CREATE INDEX IF NOT EXISTS idx_plan_placements_geom_gist ON plan_placements USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_plan_placements_plan_id ON plan_placements (plan_id);
CREATE INDEX IF NOT EXISTS idx_plan_placements_ward_id ON plan_placements (ward_id);

-- Verification query helper: ensure no overlapping ward polygons
-- SELECT a.id, b.id FROM wards a JOIN wards b ON a.id < b.id AND ST_Overlaps(a.geom, b.geom);
