# Deployment evidence — Path A: Compute Engine VM + cron (without Docker)

VM `mobilite-etl` (e2-standard-2, Debian 12, Python 3.11.2) in `northamerica-northeast1-a`. Set up by the startup script
`deploy/vm_startup.sh` (installs `python3-venv`, copies the code from the bucket, builds the venv). The job is
`deploy/run.sh`, which reads the secrets from Secret Manager at run time, so no `.env` file exists on the VM.
The schedule is the root crontab `deploy/crontab.txt`, with the VM clock set to Montréal time.

## VM

```yaml
machineType: e2-standard-2
name: mobilite-etl
serviceAccounts:
- scopes:
  - https://www.googleapis.com/auth/cloud-platform
status: RUNNING
zone: northamerica-northeast1-a
```

## Scheduler configuration, run logs and exit codes (printed on the VM)

For the evidence, a one-off cron line was added for 18:16 the same evening, so that the first run was really started by
cron. It was removed afterwards; the crontab below is the final one (monthly).

```
##### timedatectl
                Time zone: America/Toronto (EST, -0500)
##### crontab -l (root)
# AI-assisted (Claude): Path A schedule (root crontab on the VM, installed with: sudo crontab deploy/crontab.txt)
# The VM clock is set to Montréal time (sudo timedatectl set-timezone America/Toronto), so 06:15 is local time.
# The 1st of every month at 06:15. The season/month are fixed to the demo month (July 2021), because only the
# 2021 file is in the bucket; in production they would be the previous month.
15 6 1 * * /opt/mobilite/deploy/run.sh --season 2021 --month 7 >> /var/log/mobilite/cron.log 2>&1
##### /var/log/mobilite/cron.log (run started by cron)
=== 2026-12-19T18:16:05-05:00 start: run_pipeline --season 2021 --month 7
bronze store: MongoDB Atlas
bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2021/: 2 file(s)
silver ← 2021_donnees_ouvertes.csv [era_b] 5,566,351 → 5,481,219 rows; warnings: none
gold store: Neon PostgreSQL
gold: {'gold.daily_rides': 221, 'gold.hourly_profile': 24, 'gold.station_day': 146197, 'gold.weather_daily': 365, 'gold.weather_hourly': 26304, 'ops.schema_registry': 6, 'ops.dq_results': 123}
done in 420.3s
=== 2026-12-19T18:23:09-05:00 exit code: 0
##### /var/log/mobilite/manual.log (run 2 by hand, then the stopped run)
=== 2026-12-19T18:23:57-05:00 start: run_pipeline --season 2021 --month 7
bronze store: MongoDB Atlas
bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2021/: 2 file(s)
silver ← 2021_donnees_ouvertes.csv [era_b] 5,566,351 → 5,481,219 rows; warnings: none
gold store: Neon PostgreSQL
gold: {'gold.daily_rides': 221, 'gold.hourly_profile': 24, 'gold.station_day': 146197, 'gold.weather_daily': 365, 'gold.weather_hourly': 26304, 'ops.schema_registry': 6, 'ops.dq_results': 125}
done in 446.1s
=== 2026-12-19T18:31:27-05:00 exit code: 0
=== 2026-12-19T18:31:30-05:00 start: run_pipeline --season 2025 --month 6 --skip-weather
bronze store: MongoDB Atlas
bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2025/: 1 file(s)
PIPELINE STOPPED: DonneesOuvertes2025_fake.csv: header ['START_STATION_NAME', 'STARTSTATIONARRONDISSEMENT', 'STARTSTATIONLATITUDE', 'STARTSTATIONLONGITUDE', 'ENDSTATIONNAME', 'ENDSTATIONARRONDISSEMENT', 'ENDSTATIONLATITUDE', 'ENDSTATIONLONGITUDE', 'STARTTIMEMS', 'ENDTIMEMS'] matches no registered era (already in the manifest). Register the new era in schema_registry.py before processing.
=== 2026-12-19T18:31:34-05:00 exit code: 1
##### python and secrets on disk
Python 3.11.2
. .. .ready .venv data deploy mobilite_code.tar.gz requirements.txt sql src tests 
(no .env file on the VM: secrets are read from Secret Manager by deploy/run.sh)
```

- Run 1, started by **cron** at 18:16:05: exit code **0** (420.3 s).
- Run 2, the same month started by hand: exit code **0** (446.1 s).
- Run on the fake 2025 file with a renamed column: **stopped by the schema gate**, exit code **1**.

## Idempotency (counts in Neon after each run)

```
AFTER Cloud Run run 2 (Cloud Scheduler) | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 11
AFTER VM run 1 (cron) | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 13
AFTER VM run 2 (by hand) | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 15
```

July 2021 in `gold.daily_rides` and `gold.station_day` is unchanged after the cron run and the manual run
(31 days, 885,721 rides, 20,686 station-days), and the run log in MongoDB gained one finished run per run.

The VM was stopped after these runs to avoid paying for it all month (`gcloud compute instances stop mobilite-etl`).
Start it again with `gcloud compute instances start mobilite-etl --zone northamerica-northeast1-a`; cron then runs on the 1st at 06:15.
