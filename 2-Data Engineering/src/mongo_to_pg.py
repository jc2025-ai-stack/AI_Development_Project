"""
mongo_to_pg.py — roadmap step 6: MongoDB documents → typed, keyed PostgreSQL rows.

  weather_raw   one document per month (parallel arrays)  → gold.weather_hourly   one row per hour      key ts
  file_manifest one document per raw file                  → ops.schema_registry   one row per file      key sha256
  dq_results    one document per cleaning step             → ops.dq_results        one row per document  key source_doc_id

Every row keeps source_doc_id (the Mongo _id) and loaded_at, so any row can be traced back to its document.
Loads are upserts (INSERT … ON CONFLICT (key) DO UPDATE): loading the same documents twice gives the same rows.
Works on Neon PostgreSQL and on the local SQLite fallback.
"""
# AI-assisted (Claude): this whole module was written with Claude for roadmap step 6.
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import inspect, text

from . import storage
from .bronze import WEATHER_VARS
from .storage import bronze_db, gold_engine, qualify


def _ddl(pg: bool) -> list[str]:
    """CREATE TABLE statements. Postgres gets real types; SQLite stores times and JSON as text."""
    ts = "TIMESTAMPTZ" if pg else "TEXT"
    js = "JSONB" if pg else "TEXT"
    num = "DOUBLE PRECISION" if pg else "REAL"
    big = "BIGINT" if pg else "INTEGER"
    weather_cols = ", ".join(f"{v} {num}" for v in WEATHER_VARS)
    return [
        f"""CREATE TABLE IF NOT EXISTS {qualify('gold.weather_hourly')} (
            ts {ts} PRIMARY KEY, {weather_cols},
            source_doc_id TEXT NOT NULL, loaded_at {ts} NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS {qualify('ops.schema_registry')} (
            sha256 TEXT PRIMARY KEY, file_name TEXT, path TEXT, kind TEXT, size_bytes {big}, columns {js},
            schema_era TEXT, registered_at {ts}, processed BOOLEAN, rows_in {big}, rows_out {big}, processed_at {ts},
            source_doc_id TEXT NOT NULL, loaded_at {ts} NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS {qualify('ops.dq_results')} (
            source_doc_id TEXT PRIMARY KEY, stage TEXT, file TEXT, schema_era TEXT, year INTEGER, month INTEGER,
            rows_in {big}, rows_out {big}, cleaning_log {js}, warnings {js}, partitions {js}, partition TEXT,
            seasons {js}, cross_file_duplicates_dropped {big}, note TEXT, created_at {ts}, loaded_at {ts} NOT NULL)""",
    ]


def ensure_tables() -> None:
    """Create the three tables. The first version of gold.py made the two ops tables without a key and
    without source_doc_id: those old tables are dropped once, because every row is rebuilt from Mongo."""
    eng = gold_engine(); pg = not storage.IS_SQLITE; insp = inspect(eng)
    with eng.begin() as con:
        for table in ("ops.schema_registry", "ops.dq_results"):
            schema, name = (table.split(".") if pg else (None, qualify(table)))
            if insp.has_table(name, schema=schema):
                cols = [c["name"] for c in insp.get_columns(name, schema=schema)]
                if "source_doc_id" not in cols:
                    print(f"{table}: old layout (no key, no source_doc_id) → dropped, rebuilt from Mongo")
                    con.execute(text(f"DROP TABLE {qualify(table)}"))
        for stmt in _ddl(pg):
            con.execute(text(stmt))


def _upsert(table: str, rows: list[dict], key: str, json_cols: tuple = ()) -> int:
    """INSERT … ON CONFLICT (key) DO UPDATE: a row that is already there is updated, never duplicated."""
    if not rows:
        return 0
    pg = not storage.IS_SQLITE
    cols = list(rows[0])
    values = ", ".join(f"CAST(:{c} AS JSONB)" if pg and c in json_cols else f":{c}" for c in cols)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols if c != key)
    sql = f"INSERT INTO {qualify(table)} ({', '.join(cols)}) VALUES ({values}) ON CONFLICT ({key}) DO UPDATE SET {updates}"
    with gold_engine().begin() as con:
        con.execute(text(sql), rows)
    return len(rows)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value) -> str | None:
    return None if value is None else json.dumps(value, default=str)


def _clean_number(value):
    """Mongo numbers can be float NaN when a field is missing in pandas; SQL needs NULL."""
    return None if value is None or (isinstance(value, float) and pd.isna(value)) else value


# --------------------------------------------------------------------------- weather_raw → gold.weather_hourly
def weather_rows(doc: dict) -> pd.DataFrame:
    """One weather_raw document (one month) → one row per hour, keyed by ts in UTC."""
    payload = doc["payload"]; hourly = payload["hourly"]
    # 1. check the lengths before zipping: one short array would shift every later hour, and nothing would error
    n = len(hourly["time"])
    bad = {k: len(v) for k, v in hourly.items() if len(v) != n}
    if bad:
        raise ValueError(f"{doc.get('file_name')}: time has {n} values but {bad}; not loaded")
    # 2. explode the parallel arrays: row i = (time[i], temperature_2m[i], precipitation[i], …)
    df = pd.DataFrame(hourly).reindex(columns=["time"] + WEATHER_VARS)
    # 3. type the key. Open-Meteo gives local times with ONE fixed offset for the whole response
    #    (utc_offset_seconds = -18000, GMT-5, even in summer), so UTC = local time - offset. No DST guessing.
    offset = pd.Timedelta(seconds=payload["utc_offset_seconds"])
    df["ts"] = (pd.to_datetime(df.pop("time")) - offset).dt.tz_localize("UTC")
    df = df.drop_duplicates("ts", keep="last")
    # 4. provenance: the Mongo _id of the document each row came from
    df["source_doc_id"] = str(doc["_id"])
    return df[["ts"] + WEATHER_VARS + ["source_doc_id"]]


def load_weather_hourly(years: list[int] | None = None) -> int:
    flt = {"year": {"$in": years}} if years else {}
    loaded_at = _now(); n = 0
    for doc in bronze_db()["weather_raw"].find(flt):
        df = weather_rows(doc)
        df["ts"] = df["ts"].map(lambda t: t.isoformat())
        df["loaded_at"] = loaded_at
        rows = df.astype(object).where(df.notna(), None).to_dict("records")
        n += _upsert("gold.weather_hourly", rows, key="ts")
    return n


# --------------------------------------------------------------------------- file_manifest → ops.schema_registry
def manifest_rows(docs: list[dict]) -> list[dict]:
    loaded_at = _now()
    return [{"sha256": d["sha256"], "file_name": d.get("file_name"), "path": d.get("path"), "kind": d.get("kind"),
             "size_bytes": d.get("size_bytes"), "columns": _json(d.get("columns")),     # list kept whole as JSON
             "schema_era": d.get("schema_era"), "registered_at": d.get("registered_at"), "processed": d.get("processed"),
             "rows_in": _clean_number(d.get("rows_in")), "rows_out": _clean_number(d.get("rows_out")),
             "processed_at": d.get("processed_at"), "source_doc_id": str(d["_id"]), "loaded_at": loaded_at}
            for d in docs]


# --------------------------------------------------------------------------- dq_results → ops.dq_results
def dq_rows(docs: list[dict]) -> list[dict]:
    loaded_at = _now(); rows = []
    for d in docs:
        created = getattr(d["_id"], "generation_time", None)   # a Mongo ObjectId holds its creation time
        rows.append({"source_doc_id": str(d["_id"]), "stage": d.get("stage"), "file": d.get("file"),
                     "schema_era": d.get("schema_era"), "year": _clean_number(d.get("year")), "month": _clean_number(d.get("month")),
                     "rows_in": _clean_number(d.get("rows_in")), "rows_out": _clean_number(d.get("rows_out")),
                     "cleaning_log": _json(d.get("cleaning_log")), "warnings": _json(d.get("warnings")),
                     "partitions": _json(d.get("partitions")), "partition": d.get("partition"), "seasons": _json(d.get("seasons")),
                     "cross_file_duplicates_dropped": _clean_number(d.get("cross_file_duplicates_dropped")), "note": d.get("note"),
                     "created_at": created.isoformat() if created else None, "loaded_at": loaded_at})
    return rows


JSON_COLS = ("columns", "cleaning_log", "warnings", "partitions", "seasons")


def load_mongo_tables() -> dict:
    """Step 6 in one call: the three Mongo collections → their keyed tables. Safe to run again."""
    ensure_tables(); db = bronze_db()
    return {"gold.weather_hourly": load_weather_hourly(),
            "ops.schema_registry": _upsert("ops.schema_registry", manifest_rows(list(db["file_manifest"].find({}))), "sha256", JSON_COLS),
            "ops.dq_results": _upsert("ops.dq_results", dq_rows(list(db["dq_results"].find({}))), "source_doc_id", JSON_COLS)}
