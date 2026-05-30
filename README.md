# Job Finder Agent

FastAPI service backed by a LangGraph workflow that turns a candidate profile into ranked job matches. It is designed to run on a small/free setup: no paid database, no paid queue, no required paid job API, and Gemini reranking is optional for free-tier testing.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Copy `.env.example` to `.env` and adjust only what you need.

## Run

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Example

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/agent/search `
  -ContentType "application/json" `
  -Body '{
    "query": "backend python developer",
    "location": "Remote",
    "skills": ["python", "fastapi", "postgres", "aws"],
    "experience_years": 4,
    "work_mode": "remote",
    "limit": 3
  }'
```

## Endpoints

- `GET /health` checks service health.
- `POST /agent/search` runs the LangGraph job finder agent.
- `GET /jobs/sample` returns the built-in sample job catalog.
- `GET /searches` returns recent saved searches from SQLite.
- `GET /searches/{search_id}` returns one saved search.

If `JOBFINDER_API_KEY` is set, protected endpoints require an `X-API-Key` header.

## Free Provider Options

Default mode is `JOB_PROVIDER=sample`, which never calls external services.

For a free live remote-job source, set:

```powershell
JOB_PROVIDER=remotive
```

The Remotive public API endpoint is `https://remotive.com/api/remote-jobs`. Respect their terms: link back to Remotive job URLs and avoid frequent polling. This app calls it on demand and falls back to sample jobs if it fails.

## Optional Gemini Reranking

Deterministic ranking works without an LLM. For free-tier Gemini testing:

```powershell
ENABLE_GEMINI_RERANK=true
GEMINI_API_KEY=your_key
GEMINI_MODEL=gemini-1.5-flash
```

If Gemini fails or quota is exhausted, the app keeps the deterministic ranking.

## Production Checklist

- Set `JOBFINDER_API_KEY` before exposing the API.
- Set `CORS_ORIGINS` to your actual frontend origins.
- Keep `RATE_LIMIT_PER_MINUTE` conservative for free hosting.
- Use `DATABASE_PATH` on a persistent volume if your host supports one.
- Use `JOB_PROVIDER=sample` for demos and `JOB_PROVIDER=remotive` for live remote jobs.
- Keep `ENABLE_GEMINI_RERANK=false` unless you are actively testing Gemini quota.
