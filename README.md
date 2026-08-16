# Hunt

AI career research agent: resume matching, company career pages, job-board search, interview intel, Razorpay billing.

**Keys and Supabase:** follow **[SETUP.md](SETUP.md)** — how to get every key, and what is stored on Supabase.

## Run

Free a few GB of disk first (this machine was at 100% when Hunt was scaffolded), then:

```bash
cp .env.example .env
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). Sign up, upload a resume, click **Hunt now**.

Without Docker (Postgres + Redis on localhost):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
uvicorn api.main:app --reload --port 8000
# other terminal
cd web && npm install && npm run dev
```

Celery (optional):

```bash
celery -A worker.celery_app:celery worker --loglevel=info
celery -A worker.celery_app:celery beat --loglevel=info
```

## Configure

See [SETUP.md](SETUP.md) for where to create each key. Production data (users, profiles, jobs, matches, resume files) goes to **Supabase**.

## Product notes

- **Regional vs Global** feeds. Global only if the listing allows other-country applicants.
- Career pages (Infosys, Amex, …) are canonical; Naukri/LinkedIn are search-discovered extras.
- A **search** is a Hunt run or a new interview brief. Cached views are free. 10 free searches / month, then Pro or credit packs.
