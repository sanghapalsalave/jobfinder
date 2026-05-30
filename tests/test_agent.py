import pytest

from app.agent import create_job_finder_graph, run_job_finder
from app.models import CandidateProfile, JobPosting, JobSearchResponse, WorkMode
from app.providers import JobProvider


@pytest.mark.asyncio
async def test_job_finder_returns_ranked_matches():
    response = await run_job_finder(
        CandidateProfile(
            query="python fastapi",
            location="Remote",
            skills=["python", "fastapi", "postgres"],
            experience_years=4,
            work_mode=WorkMode.remote,
            limit=2,
        )
    )

    assert response.matches
    assert len(response.matches) <= 2
    assert response.matches[0].score >= response.matches[-1].score
    assert response.trace[-1].node == "summarize"


@pytest.mark.asyncio
async def test_job_finder_handles_no_matches():
    response = await run_job_finder(
        CandidateProfile(
            query="cobol mainframe",
            location="Remote",
            skills=["cobol"],
            experience_years=1,
            work_mode=WorkMode.remote,
        )
    )

    assert response.matches == []
    assert "No matching jobs" in response.summary


class FakeProvider(JobProvider):
    async def search(self, profile: CandidateProfile) -> list[JobPosting]:
        return [
            JobPosting(
                id="fake-1",
                title="Python API Engineer",
                company="TestCo",
                location="Remote",
                work_mode=WorkMode.remote,
                description="Build APIs with Python and FastAPI.",
                skills=["python", "fastapi"],
                experience_min=1,
                salary_min=100000,
                salary_max=130000,
                apply_url="https://example.com/fake-1",
                source="fake",
            )
        ]


@pytest.mark.asyncio
async def test_graph_accepts_injected_provider():
    graph = create_job_finder_graph(provider=FakeProvider())
    result = await graph.ainvoke(
        {
            "profile": CandidateProfile(
                query="python api",
                location="Remote",
                skills=["python"],
                experience_years=2,
                work_mode=WorkMode.remote,
            ),
            "trace": [],
        }
    )
    response = JobSearchResponse(
        profile=result["profile"],
        matches=result["ranked_jobs"],
        summary=result["summary"],
        trace=result["trace"],
    )

    assert response.matches[0].job.source == "fake"
