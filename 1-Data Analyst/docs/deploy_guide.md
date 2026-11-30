# Deploying the Sprint 1 dashboard on GCP — two paths

Every sprint in this course ships in two variants. You must be able to explain, in an interview, what the container
buys you and what it costs you.

Prerequisites: a GCP project with billing (free tier is enough), `gcloud` CLI authenticated, the Neon
`DATABASE_URL` (read-only role), and the dashboard running locally with `streamlit run app/dashboard.py`.

## Path A — without Docker

### A1. Streamlit Community Cloud (simplest)
1. Push the repository to GitHub (public, or private with the Streamlit app authorised).
2. On share.streamlit.io → *New app* → repository, branch, `app/dashboard.py`.
3. *Advanced settings → Secrets*: add `DATABASE_URL = "postgresql://…?sslmode=require"`.
4. Deploy. The app rebuilds on every push.

### A2. Compute Engine VM (closer to what a company would run)
```bash
gcloud compute instances create laurier-dash --machine-type=e2-small --zone=northamerica-northeast1-a \
  --image-family=debian-12 --image-project=debian-cloud --tags=http-server
gcloud compute firewall-rules create allow-8501 --allow=tcp:8501 --target-tags=http-server
gcloud compute ssh laurier-dash --zone=northamerica-northeast1-a
# on the VM
sudo apt-get update && sudo apt-get install -y python3-venv git
git clone https://github.com/<you>/<repo>.git && cd <repo>
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
echo 'DATABASE_URL=postgresql://…?sslmode=require' > .env
# run as a service so it survives logout and reboots
sudo tee /etc/systemd/system/dashboard.service > /dev/null <<EOF
[Unit]
Description=Place Laurier dashboard
After=network.target
[Service]
WorkingDirectory=/home/$USER/<repo>
ExecStart=/home/$USER/<repo>/.venv/bin/streamlit run app/dashboard.py --server.port 8501 --server.address 0.0.0.0
Restart=always
User=$USER
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl enable --now dashboard
```
Open `http://<external-ip>:8501`. Note what you had to install by hand — that list is the argument for Path B.

## Path B — with Docker on Cloud Run

`Dockerfile` (at the repository root):
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8080
CMD streamlit run app/dashboard.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
```
`.dockerignore`: `.venv`, `.env`, `notebooks/01_*`, `tests/ground_truth`, `__pycache__`.

```bash
docker build -t laurier-dash . && docker run -p 8080:8080 --env-file .env laurier-dash     # test locally
gcloud services enable run.googleapis.com artifactregistry.googleapis.com
gcloud run deploy laurier-dash --source . --region northamerica-northeast1 --allow-unauthenticated \
  --set-env-vars DATABASE_URL="postgresql://…?sslmode=require"
```
Cloud Run builds the image, stores it in Artifact Registry and gives you an HTTPS URL. Scale-to-zero means it costs
nothing when nobody looks at it (and a few seconds of cold start when someone does).

Never bake `DATABASE_URL` into the image; pass it as an environment variable or through Secret Manager
(`--set-secrets DATABASE_URL=laurier-db-url:latest`).

## What to write in your README

| | Path A (VM) | Path B (Cloud Run) |
|---|---|---|
| Steps done by hand | … | … |
| Time to redeploy after a code change | … | … |
| Monthly cost estimate | … | … |
| What breaks if Python or a library is upgraded on the host | … | … |
| Where the secret lives | … | … |

Fill the table from your own experience; that is the interview answer to "why containers?".
