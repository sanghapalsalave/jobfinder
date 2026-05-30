from __future__ import annotations

import json
import logging

import httpx

from app.models import CandidateProfile, RankedJob


logger = logging.getLogger(__name__)


class GeminiReranker:
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 10.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def rerank(self, profile: CandidateProfile, matches: list[RankedJob]) -> list[RankedJob]:
        if not matches:
            return matches

        prompt = {
            "task": "Return only JSON: an array of job ids ordered best-to-worst for this candidate.",
            "candidate": profile.model_dump(mode="json"),
            "jobs": [
                {
                    "id": match.job.id,
                    "title": match.job.title,
                    "company": match.job.company,
                    "location": match.job.location,
                    "work_mode": match.job.work_mode.value,
                    "skills": match.job.skills,
                    "experience_min": match.job.experience_min,
                    "salary_min": match.job.salary_min,
                    "salary_max": match.job.salary_max,
                    "description": match.job.description[:1000],
                }
                for match in matches
            ],
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    url,
                    params={"key": self.api_key},
                    json={"contents": [{"parts": [{"text": json.dumps(prompt)}]}]},
                )
                response.raise_for_status()
            text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            ordered_ids = self._parse_ids(text)
        except Exception:
            logger.exception("Gemini reranking failed; keeping deterministic ranking.")
            return matches

        by_id = {match.job.id: match for match in matches}
        reranked = [by_id[job_id] for job_id in ordered_ids if job_id in by_id]
        reranked.extend(match for match in matches if match.job.id not in set(ordered_ids))
        return reranked

    @staticmethod
    def _parse_ids(text: str) -> list[str]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.removeprefix("json").strip()
        data = json.loads(cleaned)
        if not isinstance(data, list):
            return []
        return [str(item) for item in data]
