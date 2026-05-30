from __future__ import annotations

from contextlib import asynccontextmanager
from time import monotonic

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.agent import run_job_finder
from app.models import CandidateProfile, JobSearchResponse, JobPosting
from app.sample_jobs import SAMPLE_JOBS
from app.storage import SearchStore


settings = get_settings()
search_store = SearchStore(settings.database_path)


class InMemoryRateLimiter:
    def __init__(self, requests_per_minute: int) -> None:
        self.requests_per_minute = requests_per_minute
        self._hits: dict[str, list[float]] = {}

    def check(self, key: str) -> None:
        if self.requests_per_minute <= 0:
            return
        now = monotonic()
        window_start = now - 60
        hits = [hit for hit in self._hits.get(key, []) if hit >= window_start]
        if len(hits) >= self.requests_per_minute:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
        hits.append(now)
        self._hits[key] = hits


rate_limiter = InMemoryRateLimiter(settings.rate_limit_per_minute)


@asynccontextmanager
async def lifespan(_: FastAPI):
    search_store.initialize()
    yield


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key")


def enforce_rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    rate_limiter.check(client)


api_dependencies = [Depends(require_api_key), Depends(enforce_rate_limit)]


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="FastAPI API for finding and ranking jobs with a LangGraph workflow.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "environment": settings.environment,
        "provider": settings.provider,
        "version": settings.app_version,
    }


@app.get("/jobs/sample", response_model=list[JobPosting])
async def sample_jobs() -> list[JobPosting]:
    return SAMPLE_JOBS


@app.post("/agent/search", response_model=JobSearchResponse, dependencies=api_dependencies)
async def search_jobs(profile: CandidateProfile) -> JobSearchResponse:
    response = await run_job_finder(profile)
    response.search_id = search_store.save_search(profile, response)
    return response


@app.get("/searches", dependencies=api_dependencies)
async def list_searches(limit: int = 20) -> list[dict[str, object]]:
    return search_store.list_searches(limit=max(1, min(limit, 100)))


@app.get("/searches/{search_id}", dependencies=api_dependencies)
async def get_search(search_id: str) -> dict[str, object]:
    search = search_store.get_search(search_id)
    if search is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search not found")
    return search
