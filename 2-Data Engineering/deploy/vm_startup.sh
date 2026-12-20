#!/bin/bash
# AI-assisted (Claude): Path A, Compute Engine VM startup script (runs as root at every boot; does the setup once).
# Installs Python, copies the code from the bucket, creates the venv. Secrets are NOT written here:
# deploy/run.sh reads them from Secret Manager each time it runs.
BUCKET=proven-cosine-366214-mobilite
if [ ! -f /opt/mobilite/.ready ]; then
  apt-get update && apt-get install -y python3-venv
  mkdir -p /opt/mobilite /var/log/mobilite && cd /opt/mobilite
  gcloud storage cp "gs://$BUCKET/code/mobilite_code.tar.gz" . && tar xzf mobilite_code.tar.gz
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
  chmod +x deploy/run.sh
  touch .ready
fi
