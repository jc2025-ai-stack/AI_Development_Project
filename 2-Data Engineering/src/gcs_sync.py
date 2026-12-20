"""
gcs_sync.py — raw files on a fresh machine (Cloud Run Job container, new VM).

The container's disk is empty at every run, so the season's raw rides files are copied from
gs://<GCS_BUCKET>/bronze/bixi/<season>/ into data/bronze/bixi/<season>/ before the pipeline starts.
A file already on disk with the same size is not downloaded again.
"""
# AI-assisted (Claude): written with Claude for the two GCP deployments.
from __future__ import annotations

from pathlib import Path

from . import config


def pull_bronze(season: int) -> list[Path]:
    from google.cloud import storage          # only needed on GCP
    client = storage.Client()
    files = []
    for blob in client.list_blobs(config.GCS_BUCKET, prefix=f"bronze/bixi/{season}/"):
        if blob.name.endswith("/"):
            continue
        dest = config.BRONZE / "bixi" / str(season) / Path(blob.name).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not (dest.exists() and dest.stat().st_size == blob.size):
            blob.download_to_filename(str(dest))
        files.append(dest)
    return files
