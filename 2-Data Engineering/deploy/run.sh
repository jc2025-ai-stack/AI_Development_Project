#!/bin/bash
# AI-assisted (Claude): Path A wrapper called by cron. Usage: deploy/run.sh --season 2021 --month 7
# Secrets come from Secret Manager at run time and only live in this process's environment (never on disk).
cd /opt/mobilite
export MONGODB_URI="$(gcloud secrets versions access latest --secret=mobilite-mongo-uri)"
export DATABASE_URL="$(gcloud secrets versions access latest --secret=mobilite-database-url)"
export MONGO_DB="$(gcloud secrets versions access latest --secret=mobilite-mongo-db)"
export GCS_BUCKET=proven-cosine-366214-mobilite
echo "=== $(date -Is) start: run_pipeline $*"
.venv/bin/python -m src.run_pipeline "$@"
code=$?
echo "=== $(date -Is) exit code: $code"
exit $code
