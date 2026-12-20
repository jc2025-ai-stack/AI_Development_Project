# LIMITATIONS — what the marts cannot tell you, and why

Sprint 2 · Mobilité Montréal · Ka Ho Chan. The numbers come from the executed notebook `notebooks/pipeline_walkthrough.ipynb`
(real BIXI seasons 2021, 2023 and 2024).

## 1. What the source data does not contain

| Missing in the source | Effect on the marts | What it would take |
|---|---|---|
| **Member flag after 2021.** The 2022+ files have no `is_member` column. | `member_share` is NULL for all 264 days of 2023 and all 366 days of 2024. We cannot say if the growth comes from members or from occasional users. | BIXI publishes the flag again, or a member/casual split per day. |
| **Station id after 2021.** The 2022+ files only have the station name. | The station key is the normalised name (`name:…`). A renamed station gets a new key, so it cannot be followed across years. The busiest 2024 station (`metro mont-royal (utilites publiques / rivard)`) only appears from July 2023 and has no 2021 match. Most of the station-mix PSI of 1.762 between 2021 and 2023 is caused by the key change (codes → names), not by riders. | A stable station id in every file, plus the dates when a station opens, closes or is renamed. |
| **Native ride id.** No file has one. | `ride_id` is an md5 of the ride's own fields. Two different rides with the same stations and the same timestamps would be counted as one (50 duplicates dropped in 2023, 10 in 2024). | A ride id from BIXI. |
| **Bike type (e-bike or not).** | Durations and trips mix two different products. We cannot tell if the e-bike fleet changes the duration or the distance of trips. | A bike type column. |
| **Dock capacity.** | `gold.station_day` gives departures and arrivals, but not how full a station is. We cannot talk about empty or full stations. | Capacity per station, or station status snapshots (GBFS). |
| **2022 season.** It was not loaded. | The drift report 2021→2023 covers two years and the format change at the same time. The +76 % volume (24,802 → 43,650 rides per day) cannot be split between real growth and the new format. | Load 2022 and run 2021→2022 and 2022→2023. |

## 2. Rows the pipeline drops or changes

Every dropped row is kept in `data/silver/rejected/<file>.parquet` with its reason, so the counts below can be checked again.

- **Durations outside 60 s – 2 h are dropped**: 84,516 rides in 2021, 263,098 in 2023 and 245,589 in 2024. The marts say nothing about very short or very long rides.
- **616 real rides of 2021 are lost.** They started between 01:00 and 01:59 on 7 November 2021. That hour happens twice when the clocks go back, and the 2021 file has local times without an offset, so the time is ambiguous and becomes empty. The reason in the quarantine says `unparseable_start_ts`, which is misleading. A better fix would use the ride order or the duration to choose the offset.
- **Rides with no start station are dropped**: 4,002 in 2023 and 1,243 in 2024 (empty name and no coordinates).
- **Rides with no end station are kept** (65,781 in 2023, 72,413 in 2024). They count as departures but not as arrivals, so arrivals in `gold.station_day` are slightly too low.
- **Coordinates outside Montréal are set to NULL**: 19,542 positions in 2021, 97,327 in 2023 and 12 in 2024. The rides are kept.
- **Duration after 2021 is computed** from the two timestamps, because the 2022+ files have no duration column. The duration PSI is 0.001 for 2021→2023, so the two methods agree.

## 3. Comparisons that need care

- **Seasons cover different months.** 2021 has April to November, 2023 April to December, and 2024 all 12 months (winter service). The −18.4 % in rides per day between 2023 and 2024 (43,650 → 35,597) comes from the winter days. On the same months (April to November), 2024 is up 5.8 % (49,059 → 51,906 rides per day).
- **Station counts are not comparable across the format change**: 927 keys in 2023 and 1,066 in 2024 (station-mix PSI 0.138), and part of the difference is renamed stations.
- **KS is always "significant"** with millions of rides, so the drift flags use PSI only (0.10 moderate, 0.25 major). KS is shown for information.
- **Weather is one point for the whole island** (Open-Meteo at 45.5088, −73.5878). It is model data, not a weather station, and it does not show differences between neighbourhoods.
- **Weather is only loaded for 2021, 2023 and 2024.** The weather line breaks in 2022 in `gold.weather_daily`.

## 4. Problems I found in my own pipeline (negative results)

- **Weather was one hour early in summer (fixed).** Open-Meteo gives every month at a fixed GMT-5 (`utc_offset_seconds = -18000`, also in summer). The first version read the times as Montréal clock time, so from April to October every weather value was placed one hour too early. It also made a fake duplicate hour in March and two fake empty hours in November. I found it while copying `weather_raw` to Postgres (roadmap step 6). Now both silver and `gold.weather_hourly` use the API's offset and agree on all 26,304 hours.
- **The rainy-day count depended on row order (fixed).** A day with exactly 1.0 mm of rain could add up to 0.9999… mm and not count as rainy. The daily rain is now rounded to 0.1 mm, the API's precision: 413 rainy days out of 1,096.
- **Re-registering an unknown file did not stop at once (fixed).** `register_file` returned the old manifest document without raising. Now a file already marked `UNKNOWN` raises `SchemaDriftError` every time.
- **The cleaning log's `rows_out` per file is summed per chunk**, before the duplicates between chunks are removed (11,523,691 instead of 11,523,690 for 2023). The manifest and the notebook use the final count.
- **The gold load reads a whole season of rides in memory** (13,028,484 rides for 2024). This is why the Cloud Run Job has 8 GiB and the VM is an e2-standard-2 (8 GB). A larger city or more seasons would need the marts to be built month by month.

## 5. Data to request from BIXI and the City

1. A native ride id.
2. A stable station id in the 2022+ files, and a station history (opening, closing, renaming dates).
3. The member flag (or a daily member/casual count).
4. The bike type (mechanical or electric).
5. The dock capacity of each station, or station status snapshots.

## 6. What to monitor next

- The schema fingerprint of every new file (already a hard stop).
- The share of rides with no start or no end station, per month.
- The station-mix PSI between consecutive months, to catch renames early.
- Rides per day compared with the same month of the previous year, not with the previous month.
- The number of weather hours per month (should be 24 × days).
