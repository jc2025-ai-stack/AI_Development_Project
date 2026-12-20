# Sprint 2 · Data Engineer — Mobilité Montréal: the BIXI + weather pipeline

**420-977-VA · AI Development Project · Vanier College** · Instructor: Steve Ataky, Ph.D. · Student: **Ka Ho Chan** (solo)

A monthly batch pipeline that turns BIXI open trip data (three file formats since 2014) and Open-Meteo hourly weather into
checked marts in PostgreSQL: bronze (raw files + MongoDB) → silver (parquet, validated) → gold (Neon PostgreSQL).
It is idempotent, it stops on an unknown file format or a failed quality gate, it writes a drift report between seasons,
and it is scheduled on GCP twice: Cloud Run Job + Cloud Scheduler (Docker) and a Compute Engine VM with cron (no Docker).

## Where to look

| Deliverable | File |
|---|---|
| Executed walkthrough (evidence for every layer) | `notebooks/pipeline_walkthrough.ipynb` |
| Pipeline code | `src/` (entry point `src/run_pipeline.py`) |
| Postgres DDL | `sql/schema.sql` |
| Tests | `tests/test_pipeline.py` (`python -m pytest -q`: 8 passed, 1 skipped) |
| Architecture diagram and five decisions | `docs/ARCHITECTURE.md`, `docs/architecture_pipeline.svg` / `.png` |
| Limitations and data to request | `docs/LIMITATIONS.md` |
| Deployment evidence (both paths) | `docs/deploy_evidence/` and the table below |
| Executive summary (one page) | `docs/EXECUTIVE_SUMMARY.md` |
| VM scripts (Path A) | `deploy/vm_startup.sh`, `deploy/run.sh`, `deploy/crontab.txt` |
| Container (Path B) | `Dockerfile` |

## Run it from a fresh clone (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # fill MONGODB_URI (Atlas), MONGO_DB and DATABASE_URL (Neon); empty = local JSONL + SQLite
```

Create the Postgres tables once (optional, the loads also create them): run `sql/schema.sql` in the Neon SQL editor.

**Real BIXI data.** Download and unzip the three seasons into `data/bronze/bixi/<season>/` (CC BY 4.0):

```powershell
mkdir data\bronze\bixi\2021, data\bronze\bixi\2023, data\bronze\bixi\2024
curl.exe -L -o data\bronze\bixi\2021\Historique-BIXI-2021.zip https://cdn.bixi.com/wp-content/uploads/2023/06/Historique-BIXI-2021.zip
curl.exe -L -o data\bronze\bixi\2023\DonneesOuvertes2023_12.zip https://cdn.bixi.com/wp-content/uploads/2024/01/DonneesOuvertes2023_12.zip
curl.exe -L -o data\bronze\bixi\2024\DonneesOuvertes2024.zip https://cdn.bixi.com/wp-content/uploads/2025/01/DonneesOuvertes2024_010203040506070809101112.zip
tar -xf data\bronze\bixi\2021\Historique-BIXI-2021.zip -C data\bronze\bixi\2021
tar -xf data\bronze\bixi\2023\DonneesOuvertes2023_12.zip -C data\bronze\bixi\2023
tar -xf data\bronze\bixi\2024\DonneesOuvertes2024.zip -C data\bronze\bixi\2024
```

Rename the extracted CSVs so the file name contains the season: `2021_donnees_ouvertes.csv` and `2021_stations.csv`,
`DonneesOuvertes2023.csv`, `DonneesOuvertes2024.csv` (inside the zips they are called `DonneesOuvertes (1).csv` and similar).
`src/download_bixi.py` is not used: it takes the season from the first year in the URL, which is the upload folder
(`2023/06` for the 2021 file), so it would file the data under the wrong season.

**Run the pipeline** (each season about 3 to 5 minutes; the weather for the season is fetched from Open-Meteo):

```powershell
.\.venv\Scripts\python.exe -m src.run_pipeline --season 2021
.\.venv\Scripts\python.exe -m src.run_pipeline --season 2023
.\.venv\Scripts\python.exe -m src.run_pipeline --season 2024
.\.venv\Scripts\python.exe -m src.run_pipeline --drift 2021 2023
.\.venv\Scripts\python.exe -m src.run_pipeline --drift 2023 2024
.\.venv\Scripts\python.exe -m src.run_pipeline --season 2021 --month 7      # one month: what the scheduler runs
.\.venv\Scripts\python.exe -m pytest -q
```

The command exits with **0** when the run is complete and **1** when it is stopped (unknown file format or failed quality gate).
Then open `notebooks/pipeline_walkthrough.ipynb` with the `.venv` kernel and run it top to bottom.

## What was run

| Season | Format | Rides in → kept | Dropped (all kept in `data/silver/rejected/`) |
|---|---|---|---|
| 2021 | era_b (`emplacement_pk_*` + station file) | 5,566,351 → 5,481,219 | 85,132 (1.5 %) |
| 2023 | era_c (names, epoch ms UTC) | 11,790,840 → 11,523,690 | 267,150 (2.3 %) |
| 2024 | era_c | 13,275,326 → 13,028,484 | 246,842 (1.9 %) |

Weather: 36 months (2021, 2023, 2024), 26,304 hours, no gap and no duplicate. Drift reports: 2021→2023 (across the 2022
format change) and 2023→2024 (inside the new format), in `ops.drift_report`.

## Deployment on GCP (both paths)

Both paths run the same command, `python -m src.run_pipeline --season 2021 --month 7`, on the 1st of every month at 06:15
(Montréal time), against the same MongoDB Atlas and Neon databases. Only the 2021 raw files (and the fake 2025 file for the
stopped run) are in the bucket `gs://proven-cosine-366214-mobilite/bronze/bixi/`, so the scheduled month is fixed to July 2021
for the demo. **Raw files on GCP:** both machines start with an empty `data/`, so `src/gcs_sync.py` copies the season's files
from the bucket at the start of the run. I chose this over downloading from bixi.com at run time because the BIXI URLs change
every season and the bucket is our bronze copy; it is simpler than mounting the bucket with gcsfuse.
Full logs and configurations: `docs/deploy_evidence/path_a_vm_cron.md` and `docs/deploy_evidence/path_b_cloud_run_job.md`.

| Run (July 2021, then the fake file) | Path A: VM + cron | Path B: Cloud Run Job + Scheduler |
|---|---|---|
| Run 1 | started by cron, exit 0, 420.3 s | started by hand, exit 0, 282.1 s |
| Run 2, same month | started by hand, exit 0, 446.1 s | started by Cloud Scheduler, exit 0, 383.2 s |
| Fake 2025 file (renamed column) | `PIPELINE STOPPED`, exit 1 | `PIPELINE STOPPED`, exit 1, failed execution |
| July 2021 after each run | 31 days, 885,721 rides, 20,686 station-days | same |

**Comparison from my own experience**

| | Path A (VM + cron) | Path B (Cloud Run Job + Scheduler) |
|---|---|---|
| Steps done by hand | create the VM with a startup script, upload the code to the bucket, give the VM access to Secret Manager, set the VM time zone, install the crontab over SSH (PowerShell broke the quoting, so I had to copy a shell script to the VM and run it) | enable the APIs, create the 3 secrets, one `gcloud run jobs deploy --source .`, give the service account `run.invoker`, create the scheduler job |
| Time to redeploy after a code change | rebuild the code archive, upload it, SSH in, unpack it (and `pip install` again if the requirements change): several manual steps | one command; Cloud Build rebuilt and deployed the image in about 4 minutes |
| What runs when nothing is scheduled (and what it costs) | the VM runs and is billed all month for a job of about 7 minutes; I stopped it after the tests | nothing; billing only during each run (about 5 to 6 minutes) |
| Where the secrets live | Secret Manager; `deploy/run.sh` reads them into the process environment at run time; no `.env` on the VM | Secret Manager; Cloud Run injects them as environment variables; the job only holds references |
| How you know a run failed | an `exit code: 1` line in `/var/log/mobilite/cron.log` and a failed run in `pipeline_runs`; nobody is alerted unless I add log-based alerting | the execution is marked failed (failed count 1) in the console and in `gcloud run jobs executions list`; an alert on failed executions is one setting |
| What breaks if Python or a library is upgraded on the host | the VM uses Debian's Python 3.11.2 while I develop on 3.12; an OS upgrade can change Python and break the venv | nothing on the host: the image fixes Python 3.12 and the libraries at build time; but `requirements.txt` uses `>=`, so a rebuild can pull newer versions (pinning them is the next step) |

**Resources left on GCP:** the bucket, the three secrets, the Cloud Run Job and its monthly scheduler (next run 1 January 2027;
pause it with `gcloud scheduler jobs pause mobilite-etl-monthly --location northamerica-northeast1`), and the stopped VM
(no compute cost while stopped; its disk is still billed).

## Personal data and Québec Law 25

The project holds **no personal data**. The BIXI open data describes trips between stations (times, stations, coordinates of
stations, and a member flag before 2022) with no user id, and the weather data describes the city, not people. The notebook
only shows aggregates and file-level counts.

If the rides carried a user id, I would: keep it out of MongoDB and the marts, replace it with a salted hash in silver,
keep the salt in Secret Manager, aggregate before any chart (no per-user rows in gold), limit access to silver with IAM,
set a retention period for raw files, and document the purpose of the data, as Law 25 requires.

Secrets (`MONGODB_URI`, `DATABASE_URL`) are in `.env` locally (git-ignored) and in Secret Manager on GCP. They are never in
the code, the Docker image (`.dockerignore`, `.gcloudignore`), the notebook or the logs (`storage.py` prints only the store type).

## Data sources and licences

- **BIXI Montréal open data**, trip history 2021, 2023, 2024 — CC BY 4.0. <https://bixi.com/en/open-data>
- **Open-Meteo** historical weather API (archive) — CC BY 4.0. <https://open-meteo.com>

## Use of AI

I used Claude (Anthropic) as a coding assistant. Every block it generated or changed is marked with
`# AI-assisted (Claude)` in the code, the SQL, the scripts and the notebook cells. The starter code (`src/`, `sql/`, `tests/`,
`Dockerfile`) comes from the instructor's package; the AI-assisted parts are the changes and additions I made to it:
the quarantine and rule 1b in `silver.py`, the weather time-zone fix, `src/mongo_to_pg.py` (MongoDB → PostgreSQL),
`src/gcs_sync.py`, the `deploy/` scripts, the notebook cells and the documents in `docs/`. I checked and ran all of it
and I can explain each part.
