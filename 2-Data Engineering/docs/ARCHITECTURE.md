# Architecture and design decisions — Sprint 2

Mobilité Montréal · BIXI + weather pipeline · Ka Ho Chan

![Architecture](architecture_pipeline.svg)

(PNG copy: `architecture_pipeline.png`.)

## How the data moves

1. **Sources.** BIXI publishes one CSV per season, in three formats since 2014. Open-Meteo's archive API gives hourly weather for Montréal, one call per month.
2. **Bronze.** Raw files are kept as received (GCS bucket on GCP, `data/bronze/` locally). MongoDB Atlas stores the documents: the file manifest (sha256, header, era), the raw weather JSON, the run log, the data-quality results and the drift reports.
3. **Silver.** The schema registry finds the era from the header and maps it to one ride format. The cleaning rules count what they fix, the pandera gates stop the run when something is wrong, and every dropped row goes to a quarantine file. Rides are written as parquet, partitioned by season and month. Weather becomes one row per hour.
4. **Gold.** Neon PostgreSQL holds the marts (`gold.*`) and the operations tables (`ops.*`). The MongoDB documents are copied there as typed rows with a key and a `source_doc_id` (roadmap step 6).
5. **Consumers.** The City's analysts and dashboards, the Sprint 3 feature store, and the data engineer during an incident.
6. **Orchestration.** One command runs one month. It is scheduled twice on GCP: Cloud Scheduler → Cloud Run Job (Docker), and cron on a Compute Engine VM (no Docker). Secrets come from Secret Manager at run time.

## Five design decisions

### 1. Rides go to parquet and Postgres, not to MongoDB

**Chosen:** MongoDB only stores documents (manifest, raw API JSON, logs). Rides are stored as parquet in silver, and only their aggregates go to Postgres.
**Rejected:** storing every ride as a MongoDB document.
**Why:** there are 30,033,393 rides in silver for three seasons. That is far more than the 512 MB of the free Atlas cluster. Rides also have a fixed set of columns, and the marts read a few columns over millions of rows, which is what a columnar file is good at. The documents that really are nested and change shape (the API JSON, the cleaning log) are the ones that stay in MongoDB.

### 2. Delete-insert by (season, month) for the marts, upsert on a key for the MongoDB copies

**Chosen:** each mart load deletes the season and month it is about to write, then inserts them again. The tables copied from MongoDB use `INSERT … ON CONFLICT (key) DO UPDATE` on a natural key (`ts`, `sha256`) or on the document id.
**Rejected:** appending rows, or a row-by-row upsert for the marts too.
**Why:** appending doubles the counts every time a month is re-run. A row upsert on `gold.station_day` would leave old rows behind when a re-run has fewer rows, for example after a station is renamed and gets a new key. Delete-insert replaces the whole partition, so re-running July 2021 gave the same 221 days, 146,197 station-days and 5,481,219 rides. For the MongoDB copies there is no partition, but each row has a stable key, so an upsert is the natural choice.

### 3. An unknown file header stops the run instead of skipping the file

**Chosen:** if a file's header matches no known era, `SchemaDriftError` is raised, the file is recorded in the manifest as `UNKNOWN`, and the run exits with code 1.
**Rejected:** skipping the file and loading the rest.
**Why:** a skipped file looks like a month with no rides. In the marts it would be read as a drop in use, not as a missing file. A stopped run is visible (failed execution in Cloud Run, exit code 1 in the cron log) and the fix is clear: add the new era to `schema_registry.py`. The 2022 format change, which removed the member flag and the station codes, is exactly the kind of change that must not pass silently.

### 4. Hard gates for impossible values, warnings for shares, and a quarantine for every dropped row

**Chosen:** pandera checks types, ranges and non-null keys after cleaning, and a failure stops the run. Share thresholds (duplicates above 5 %, missing end station above 2 %) are only warnings in `dq_results`. Each dropped row is written to `data/silver/rejected/` with its reason.
**Rejected:** making every check a hard stop, or simply filtering bad rows out.
**Why:** a range failure after cleaning means the code missed a case, so the data cannot be trusted (this is how the 2023 rides with no start station were found). A share above a threshold is real-world noise: 0.56 % of 2023 rides have no end station, and stopping the monthly run for that would help nobody. Filtering without a record would have hidden the 616 rides of 7 November 2021 that were lost in the repeated hour when the clocks went back; the quarantine is how they were found.

### 5. Cloud Run Job + Cloud Scheduler is the production path; the VM is the comparison

**Chosen:** the pipeline runs as a container that starts once a month, reads its secrets from Secret Manager, copies its raw files from the bucket and stops.
**Rejected:** a Compute Engine VM with cron as the main path.
**Why:** the job runs a few minutes a month, but a VM runs and costs money all month. On the VM I had to install Python, copy the code, build the venv and write the crontab by hand, and an OS or Python upgrade on the VM can break the job. The container fixes the Python version and the libraries in the image, and a failed run (exit code 1) is shown as a failed execution in the console without extra setup. The comparison table in the README gives the details from both deployments.
