-- Mobilité Montréal data platform — gold and ops schemas (Neon PostgreSQL)
-- 420-977-VA · Sprint 2 · Data Engineer
--
-- Bronze lives in object storage + MongoDB (manifests, raw API JSON, run logs).
-- Silver lives in parquet (uniform schema, partitioned by season/month).
-- Gold (below) is what analysts, dashboards and the Sprint 3 feature store read.
-- Loads are idempotent (delete-insert by season/month, upsert for the tables copied from Mongo),
-- so re-running a month is safe.

CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS gold.daily_rides (
    date                DATE PRIMARY KEY,
    season              INTEGER NOT NULL,
    month               INTEGER NOT NULL,
    is_weekend          BOOLEAN,
    rides               INTEGER NOT NULL,
    mean_duration_min   NUMERIC(8,2),
    median_duration_min NUMERIC(8,2),
    member_share        NUMERIC(6,4),          -- NULL from 2022: the source no longer carries the flag
    temp_mean_c         NUMERIC(6,2),
    temp_max_c          NUMERIC(6,2),
    precip_mm           NUMERIC(8,2),
    schema_era          TEXT
);

CREATE TABLE IF NOT EXISTS gold.hourly_profile (
    season  INTEGER NOT NULL,
    hour    INTEGER NOT NULL CHECK (hour BETWEEN 0 AND 23),
    rides   INTEGER NOT NULL,
    share   NUMERIC(8,6),
    PRIMARY KEY (season, hour)
);

CREATE TABLE IF NOT EXISTS gold.station_day (
    date        DATE NOT NULL,
    season      INTEGER NOT NULL,
    month       INTEGER NOT NULL,
    station_key TEXT NOT NULL,                 -- 'code:6184' before 2022, 'name:metro mont-royal (…)' after
    departures  INTEGER NOT NULL DEFAULT 0,
    arrivals    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (date, station_key)
);
CREATE INDEX IF NOT EXISTS ix_station_day_station ON gold.station_day (station_key, date);

CREATE TABLE IF NOT EXISTS gold.weather_daily (
    date            DATE PRIMARY KEY,
    temp_mean_c     NUMERIC(6,2), temp_min_c NUMERIC(6,2), temp_max_c NUMERIC(6,2),
    precip_mm       NUMERIC(8,2), snow_cm NUMERIC(8,2), wind_max_kmh NUMERIC(6,1),
    hours_observed  INTEGER, rainy_day BOOLEAN,
    season          INTEGER, month INTEGER
);

-- AI-assisted (Claude): roadmap step 6. The three tables below are copied from MongoDB documents by
-- src/mongo_to_pg.py: typed, keyed, upserted (INSERT … ON CONFLICT (key) DO UPDATE), and every row keeps
-- source_doc_id (the Mongo _id) and loaded_at so it can be traced back to its document.

-- weather_raw (one document per month, parallel arrays) → one row per hour.
-- ts = Open-Meteo local time minus utc_offset_seconds (a fixed GMT-5 for every month), stored in UTC.
CREATE TABLE IF NOT EXISTS gold.weather_hourly (
    ts                   TIMESTAMPTZ PRIMARY KEY,
    temperature_2m       DOUBLE PRECISION,     -- °C
    precipitation        DOUBLE PRECISION,     -- mm
    rain                 DOUBLE PRECISION,     -- mm
    snowfall             DOUBLE PRECISION,     -- cm
    wind_speed_10m       DOUBLE PRECISION,     -- km/h
    relative_humidity_2m DOUBLE PRECISION,     -- %
    source_doc_id        TEXT NOT NULL,
    loaded_at            TIMESTAMPTZ NOT NULL
);

-- Operational tables: this is what a data engineer is asked about in an incident review
-- file_manifest → one row per raw file, keyed by the file's sha256
CREATE TABLE IF NOT EXISTS ops.schema_registry (
    sha256 TEXT PRIMARY KEY, file_name TEXT, path TEXT, kind TEXT, size_bytes BIGINT,
    columns JSONB,                             -- the header list, kept whole
    schema_era TEXT, registered_at TIMESTAMPTZ, processed BOOLEAN, rows_in BIGINT, rows_out BIGINT, processed_at TIMESTAMPTZ,
    source_doc_id TEXT NOT NULL, loaded_at TIMESTAMPTZ NOT NULL
);
-- dq_results → one row per document (no natural key: each run writes a new document, so the key is its _id)
CREATE TABLE IF NOT EXISTS ops.dq_results (
    source_doc_id TEXT PRIMARY KEY, stage TEXT, file TEXT, schema_era TEXT, year INTEGER, month INTEGER,
    rows_in BIGINT, rows_out BIGINT, cleaning_log JSONB, warnings JSONB, partitions JSONB, partition TEXT,
    seasons JSONB, cross_file_duplicates_dropped BIGINT, note TEXT,
    created_at TIMESTAMPTZ,                    -- creation time stored inside the Mongo ObjectId
    loaded_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS ops.drift_report (
    ref_season INTEGER, cur_season INTEGER, metric TEXT, kind TEXT, value DOUBLE PRECISION, detail TEXT, flag TEXT, computed_at TEXT
);

-- Read-only role for analysts / the Sprint 1 dashboard pattern
-- CREATE ROLE analyst_ro LOGIN PASSWORD 'change-me';
-- GRANT USAGE ON SCHEMA gold, ops TO analyst_ro;
-- GRANT SELECT ON ALL TABLES IN SCHEMA gold, ops TO analyst_ro;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA gold GRANT SELECT ON TABLES TO analyst_ro;
