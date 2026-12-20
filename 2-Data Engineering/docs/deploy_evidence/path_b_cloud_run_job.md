# Deployment evidence — Path B: Cloud Run Job + Cloud Scheduler (with Docker)

Project region: `northamerica-northeast1`. Image built from the repository's `Dockerfile` by Cloud Build
(`gcloud run jobs deploy mobilite-etl --source .`). The raw files are copied from the bucket at run time (`src/gcs_sync.py`).
Secrets come from Secret Manager as environment variables: the job only holds references to them, never the values.

## Job configuration (`gcloud run jobs describe mobilite-etl`, container part)

```yaml
spec:
  template:
    spec:
      template:
        spec:
          containers:
          - args:
            - --season
            - '2021'
            - --month
            - '7'
            env:
            - name: GCS_BUCKET
              value: proven-cosine-366214-mobilite
            - name: MONGODB_URI
              valueFrom:
                secretKeyRef:
                  key: latest
                  name: mobilite-mongo-uri
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  key: latest
                  name: mobilite-database-url
            - name: MONGO_DB
              valueFrom:
                secretKeyRef:
                  key: latest
                  name: mobilite-mongo-db
            resources:
              limits:
                cpu: '2'
                memory: 8Gi
          maxRetries: 0
          timeoutSeconds: '2400'
```

## Scheduler configuration (`gcloud scheduler jobs describe mobilite-etl-monthly`)

```yaml
httpTarget:
  httpMethod: POST
  uri: https://run.googleapis.com/v2/projects/proven-cosine-366214/locations/northamerica-northeast1/jobs/mobilite-etl:run
name: projects/proven-cosine-366214/locations/northamerica-northeast1/jobs/mobilite-etl-monthly
schedule: 15 6 1 * *
scheduleTime: '2027-01-01T11:15:01.314265Z'
state: ENABLED
timeZone: America/Toronto
```

The schedule is `15 6 1 * *` in America/Toronto: the 1st of every month at 06:15. The scheduler calls the Run Admin API
with the compute service account (role `roles/run.invoker`).

## Executions (`gcloud run jobs executions list --job mobilite-etl`)

```
EXECUTION           START_TIME                   COMPLETION_TIME              SUCCEEDED_COUNT  FAILED_COUNT
mobilite-etl-xxhh4  2026-12-19T23:11:51.363587Z  2026-12-19T23:12:04.092786Z                   1
mobilite-etl-fqlg9  2026-12-19T23:04:57.651297Z  2026-12-19T23:11:34.243407Z  1
mobilite-etl-qrwhx  2026-12-19T22:59:19.655498Z  2026-12-19T23:04:11.809514Z  1
```

- `mobilite-etl-qrwhx`: run 1, started by hand (`gcloud run jobs execute mobilite-etl --wait`): **succeeded**, exit 0.
- `mobilite-etl-fqlg9`: run 2, started by **Cloud Scheduler** (`gcloud scheduler jobs run mobilite-etl-monthly`): **succeeded**, exit 0.
- `mobilite-etl-xxhh4`: run on the fake 2025 file with a renamed column
  (`--args=--season,2025,--month,6,--skip-weather`): **stopped by the schema gate**, exit 1, shown as a failed execution.

## Logs of the three executions (Cloud Logging, `resource.type="cloud_run_job"`)

```
2026-12-19T22:59:27  [mobilite-etl-qrwhx]  bronze store: MongoDB Atlas
2026-12-19T22:59:32  [mobilite-etl-qrwhx]  bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2021/: 2 file(s)
2026-12-19T23:03:27  [mobilite-etl-qrwhx]  silver ← 2021_donnees_ouvertes.csv [era_b] 5,566,351 → 5,481,219 rows; warnings: none
2026-12-19T23:03:34  [mobilite-etl-qrwhx]  gold store: Neon PostgreSQL
2026-12-19T23:04:08  [mobilite-etl-qrwhx]  gold: {'gold.daily_rides': 221, 'gold.hourly_profile': 24, 'gold.station_day': 146197, 'gold.weather_daily': 365, 'gold.weather_hourly': 26304, 'ops.schema_registry': 6, 'ops.dq_results': 97}
2026-12-19T23:04:08  [mobilite-etl-qrwhx]  done in 282.1s
2026-12-19T23:04:09  [mobilite-etl-qrwhx]  Container called exit(0).
2026-12-19T23:05:07  [mobilite-etl-fqlg9]  bronze store: MongoDB Atlas
2026-12-19T23:05:12  [mobilite-etl-fqlg9]  bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2021/: 2 file(s)
2026-12-19T23:10:30  [mobilite-etl-fqlg9]  silver ← 2021_donnees_ouvertes.csv [era_b] 5,566,351 → 5,481,219 rows; warnings: none
2026-12-19T23:10:39  [mobilite-etl-fqlg9]  gold store: Neon PostgreSQL
2026-12-19T23:11:30  [mobilite-etl-fqlg9]  gold: {'gold.daily_rides': 221, 'gold.hourly_profile': 24, 'gold.station_day': 146197, 'gold.weather_daily': 365, 'gold.weather_hourly': 26304, 'ops.schema_registry': 6, 'ops.dq_results': 110}
2026-12-19T23:11:30  [mobilite-etl-fqlg9]  done in 383.2s
2026-12-19T23:11:31  [mobilite-etl-fqlg9]  Container called exit(0).
2026-12-19T23:11:59  [mobilite-etl-xxhh4]  bronze store: MongoDB Atlas
2026-12-19T23:12:00  [mobilite-etl-xxhh4]  bronze ← gs://proven-cosine-366214-mobilite/bronze/bixi/2025/: 1 file(s)
2026-12-19T23:12:00  [mobilite-etl-xxhh4]  PIPELINE STOPPED: DonneesOuvertes2025_fake.csv: header ['START_STATION_NAME', 'STARTSTATIONARRONDISSEMENT', 'STARTSTATIONLATITUDE', 'STARTSTATIONLONGITUDE', 'ENDSTATIONNAME', 'ENDSTATIONARRONDISSEMENT', 'ENDSTATIONLATITUDE', 'ENDSTATIONLONGITUDE', 'STARTTIMEMS', 'ENDTIMEMS'] matches no registered era (already in the manifest). Register the new era in schema_registry.py before processing.
2026-12-19T23:12:01  [mobilite-etl-xxhh4]  Container called exit(1).
```

## Idempotency (counts in Neon before and after, same month run twice)

```
BEFORE cloud runs | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 9
AFTER Cloud Run run 1 | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 10
AFTER Cloud Run run 2 (Cloud Scheduler) | daily_rides 2021-07: 31 days, 885,721 rides, 31 with weather | station_day 2021-07: 20,686 rows, 885,721 departures | 2021 days with weather: 221 | weather_hourly: 26,304 | finished pipeline runs in Mongo: 11
```

The July 2021 rows in `gold.daily_rides` and `gold.station_day` did not change after two runs (31 days, 885,721 rides,
20,686 station-days), and the run log in MongoDB (`pipeline_runs`) gained one finished run per execution.
All 221 days of 2021 kept their weather, because the gold step rebuilds the missing silver weather months from MongoDB.
