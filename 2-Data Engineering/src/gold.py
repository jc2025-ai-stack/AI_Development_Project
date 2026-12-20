"""
gold.py — silver → gold marts in PostgreSQL (Neon) or SQLite fallback.

Marts (one row per …):
  gold.daily_rides      date            rides, median/mean duration, member share (NULL when the era has no flag),
                                        weather of the day (mean temp, total precip), weekday flag
  gold.hourly_profile   season × hour   share of rides starting at that hour
  gold.station_day      station × date  departures, arrivals (keyed by code: or name: key)
  gold.weather_daily    date            mean/min/max temp, precipitation, rainy-day flag
  gold.weather_hourly   hour (UTC)      Open-Meteo values straight from weather_raw (mongo_to_pg.py)
  ops.schema_registry   file            era, columns, rows in/out (from the manifest, mongo_to_pg.py)
  ops.dq_results        Mongo document  cleaning log + warnings (mongo_to_pg.py)

Loading is idempotent: every mart load deletes the partition (season/month) it is about to write;
the tables copied from Mongo are upserted on their key.
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text

from . import config
from .silver import read_silver_rides, read_silver_weather, process_weather
from .storage import gold_engine, qualify, bronze_db
from .bronze import log_run
from .mongo_to_pg import load_mongo_tables


def _delete_insert(df: pd.DataFrame, table: str, key_cols: list[str]) -> int:
    """Delete rows whose key values appear in df, then append df. Works on Postgres and SQLite."""
    eng = gold_engine(); t = qualify(table)
    if df.empty:
        return 0
    with eng.begin() as con:
        try:
            keys = df[key_cols].drop_duplicates()
            for _, row in keys.iterrows():
                cond = " AND ".join(f"{c} = :{c}" for c in key_cols)
                con.execute(text(f"DELETE FROM {t} WHERE {cond}"), {c: (row[c].item() if hasattr(row[c], 'item') else row[c]) for c in key_cols})
        except Exception:  # table may not exist yet on SQLite
            pass
    df.to_sql(t.split(".")[-1], eng, schema=(None if "." not in t else t.split(".")[0]), if_exists="append", index=False, method="multi", chunksize=5000)
    return len(df)


def build_daily_rides(rides: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    r = rides.copy(); r["date"] = r["start_ts"].dt.tz_convert(config.TZ).dt.date
    g = r.groupby("date").agg(rides=("ride_id", "count"), mean_duration_min=("duration_sec", lambda s: s.mean() / 60),
                              median_duration_min=("duration_sec", lambda s: s.median() / 60),
                              member_share=("is_member", "mean"), schema_era=("schema_era", "first")).reset_index()
    g["date"] = pd.to_datetime(g["date"]); g["season"] = g["date"].dt.year; g["month"] = g["date"].dt.month
    g["is_weekend"] = g["date"].dt.weekday >= 5
    if not weather.empty:
        w = weather.copy(); w["date"] = w["ts"].dt.tz_convert(config.TZ).dt.normalize().dt.tz_localize(None)
        wd = w.groupby("date").agg(temp_mean_c=("temp_c", "mean"), temp_max_c=("temp_c", "max"), precip_mm=("precip_mm", "sum")).reset_index()
        g = g.merge(wd, on="date", how="left")
    else:
        g["temp_mean_c"] = g["temp_max_c"] = g["precip_mm"] = None
    return g[["date", "season", "month", "is_weekend", "rides", "mean_duration_min", "median_duration_min", "member_share", "temp_mean_c", "temp_max_c", "precip_mm", "schema_era"]]


def build_hourly_profile(rides: pd.DataFrame) -> pd.DataFrame:
    r = rides.copy(); r["hour"] = r["start_ts"].dt.tz_convert(config.TZ).dt.hour; r["season"] = r["season"].astype(int)
    g = r.groupby(["season", "hour"]).size().rename("rides").reset_index()
    g["share"] = g["rides"] / g.groupby("season")["rides"].transform("sum")
    return g


def build_station_day(rides: pd.DataFrame) -> pd.DataFrame:
    r = rides.copy(); r["date"] = pd.to_datetime(r["start_ts"].dt.tz_convert(config.TZ).dt.date)
    dep = r.groupby(["date", "start_station_key"]).size().rename("departures").reset_index().rename(columns={"start_station_key": "station_key"})
    arr = r.dropna(subset=["end_station_key"]).groupby(["date", "end_station_key"]).size().rename("arrivals").reset_index().rename(columns={"end_station_key": "station_key"})
    g = dep.merge(arr, on=["date", "station_key"], how="outer").fillna({"departures": 0, "arrivals": 0})
    g["season"] = g["date"].dt.year; g["month"] = g["date"].dt.month
    return g[["date", "season", "month", "station_key", "departures", "arrivals"]]


def build_weather_daily(weather: pd.DataFrame) -> pd.DataFrame:
    if weather.empty:
        return pd.DataFrame()
    w = weather.copy(); w["date"] = w["ts"].dt.tz_convert(config.TZ).dt.normalize().dt.tz_localize(None)
    g = w.groupby("date").agg(temp_mean_c=("temp_c", "mean"), temp_min_c=("temp_c", "min"), temp_max_c=("temp_c", "max"),
                              precip_mm=("precip_mm", "sum"), snow_cm=("snow_cm", "sum"), wind_max_kmh=("wind_kmh", "max"),
                              hours_observed=("temp_c", "count")).reset_index()
    # AI-assisted (Claude): Open-Meteo gives 0.1 mm steps; without rounding, a 1.0 mm day can sum to 0.9999… and the flag depends on row order
    g["precip_mm"] = g["precip_mm"].round(1)
    g["rainy_day"] = g["precip_mm"] >= 1.0; g["season"] = g["date"].dt.year; g["month"] = g["date"].dt.month
    return g


def _rebuild_missing_silver_weather(seasons: list[int]) -> None:
    """AI-assisted (Claude): on a fresh machine (Cloud Run, new VM) silver only has the month just fetched.
    The other months of the season are rebuilt from their weather_raw documents in Mongo (no API call),
    so daily_rides does not lose the weather of the months that were not re-run."""
    for s in seasons:
        for d in bronze_db()["weather_raw"].find({"year": s}, {"year": 1, "month": 1}):
            if not (config.SILVER / "weather" / f"weather_{s}-{d['month']:02d}.parquet").exists():
                process_weather(s, d["month"])


def load_gold(seasons: list[int] | None = None) -> dict:
    if seasons:
        _rebuild_missing_silver_weather(seasons)
    rides = read_silver_rides(seasons); weather = read_silver_weather()
    if rides.empty:
        raise RuntimeError("no silver rides to load")
    counts = {}
    daily = build_daily_rides(rides, weather); counts["gold.daily_rides"] = _delete_insert(daily, "gold.daily_rides", ["season", "month"])
    hp = build_hourly_profile(rides); counts["gold.hourly_profile"] = _delete_insert(hp, "gold.hourly_profile", ["season"])
    sd = build_station_day(rides); counts["gold.station_day"] = _delete_insert(sd, "gold.station_day", ["season", "month"])
    wd = build_weather_daily(weather)
    if not wd.empty:
        counts["gold.weather_daily"] = _delete_insert(wd, "gold.weather_daily", ["season", "month"])
    # AI-assisted (Claude): roadmap step 6. The Mongo documents become typed, keyed rows (upsert, source_doc_id, loaded_at)
    # instead of the old delete-all + append copy of the ops tables.
    counts.update(load_mongo_tables())
    log_run("gold.load", "ok", **counts)
    return counts
