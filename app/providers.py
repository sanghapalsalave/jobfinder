from __future__ import annotations

from abc import ABC, abstractmethod
from html import unescape
import logging
import re

import httpx

from app.config import Settings
from app.models import CandidateProfile, JobPosting, WorkMode
from app.sample_jobs import SAMPLE_JOBS


logger = logging.getLogger(__name__)


class JobProvider(ABC):
    @abstractmethod
    async def search(self, profile: CandidateProfile) -> list[JobPosting]:
        """Return candidate jobs for the profile."""


class SampleJobProvider(JobProvider):
    async def search(self, profile: CandidateProfile) -> list[JobPosting]:
        query_terms = {term.lower() for term in profile.query.split() if term.strip()}

        def matches(job: JobPosting) -> bool:
            searchable = " ".join([job.title, job.company, job.description, *job.skills]).lower()
            query_match = not query_terms or any(term in searchable for term in query_terms)
            location_match = (
                not profile.location
                or profile.location.lower() in job.location.lower()
                or profile.location.lower() == "remote"
                and job.work_mode == WorkMode.remote
            )
            mode_match = profile.work_mode == WorkMode.any or job.work_mode == profile.work_mode
            salary_match = profile.salary_min is None or job.salary_max is None or job.salary_max >= profile.salary_min
            return query_match and location_match and mode_match and salary_match

        return [job for job in SAMPLE_JOBS if matches(job)]


class RemotiveJobProvider(JobProvider):
    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds

    async def search(self, profile: CandidateProfile) -> list[JobPosting]:
        params: dict[str, str | int] = {"search": profile.query, "limit": min(profile.limit * 5, 50)}
        if profile.company:
            params["company_name"] = profile.company
        if profile.category:
            params["category"] = profile.category

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.get(self.base_url, params=params)
            response.raise_for_status()
        payload = response.json()
        jobs = [self._to_job(raw) for raw in payload.get("jobs", [])]
        return [job for job in jobs if self._matches_profile(profile, job)]

    def _to_job(self, raw: dict[str, object]) -> JobPosting:
        raw_id = str(raw.get("id", ""))
        description = _strip_html(str(raw.get("description") or ""))
        salary_min, salary_max = _parse_salary(str(raw.get("salary") or ""))
        return JobPosting(
            id=f"remotive-{raw_id}",
            source="remotive",
            source_id=raw_id,
            title=str(raw.get("title") or "Untitled role"),
            company=str(raw.get("company_name") or "Unknown company"),
            company_logo=str(raw.get("company_logo") or "") or None,
            location=str(raw.get("candidate_required_location") or "Remote"),
            work_mode=WorkMode.remote,
            description=description,
            skills=_infer_skills(description),
            experience_min=_infer_experience_min(description),
            salary_min=salary_min,
            salary_max=salary_max,
            apply_url=str(raw.get("url") or ""),
            posted_at=str(raw.get("publication_date") or "") or None,
            job_type=str(raw.get("job_type") or "") or None,
        )

    @staticmethod
    def _matches_profile(profile: CandidateProfile, job: JobPosting) -> bool:
        location_match = (
            not profile.location
            or profile.location.lower() in job.location.lower()
            or profile.location.lower() == "remote"
        )
        mode_match = profile.work_mode in (WorkMode.any, WorkMode.remote)
        salary_match = profile.salary_min is None or job.salary_max is None or job.salary_max >= profile.salary_min
        return location_match and mode_match and salary_match


class FallbackJobProvider(JobProvider):
    def __init__(self, primary: JobProvider, fallback: JobProvider | None = None) -> None:
        self.primary = primary
        self.fallback = fallback or SampleJobProvider()

    async def search(self, profile: CandidateProfile) -> list[JobPosting]:
        try:
            jobs = await self.primary.search(profile)
            if jobs:
                return jobs
        except httpx.HTTPError:
            logger.exception("Primary job provider failed; using fallback provider.")
        return await self.fallback.search(profile)


def create_job_provider(settings: Settings) -> JobProvider:
    if settings.provider == "remotive":
        return FallbackJobProvider(
            RemotiveJobProvider(settings.remotive_base_url, settings.request_timeout_seconds),
            SampleJobProvider(),
        )
    return SampleJobProvider()


def _strip_html(value: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(without_tags)).strip()


def _parse_salary(value: str) -> tuple[int | None, int | None]:
    numbers = [int(match.replace(",", "")) for match in re.findall(r"\d[\d,]*", value)]
    if not numbers:
        return None, None
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return min(numbers[0], numbers[1]), max(numbers[0], numbers[1])


def _infer_experience_min(description: str) -> int:
    match = re.search(r"(\d+)\+?\s*(?:years|yrs)", description, re.IGNORECASE)
    return int(match.group(1)) if match else 0


def _infer_skills(description: str) -> list[str]:
    known = [
        "python",
        "fastapi",
        "django",
        "flask",
        "postgres",
        "sql",
        "aws",
        "gcp",
        "azure",
        "docker",
        "kubernetes",
        "terraform",
        "react",
        "typescript",
        "javascript",
        "node",
        "langgraph",
        "langchain",
        "redis",
    ]
    text = description.lower()
    return sorted(skill for skill in known if skill in text)
