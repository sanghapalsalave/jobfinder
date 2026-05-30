from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.llm import GeminiReranker
from app.models import AgentTraceStep, CandidateProfile, JobPosting, JobSearchResponse, RankedJob, WorkMode
from app.providers import JobProvider, create_job_provider


class JobFinderState(TypedDict, total=False):
    profile: CandidateProfile
    jobs: list[JobPosting]
    ranked_jobs: list[RankedJob]
    summary: str
    trace: list[AgentTraceStep]


def _append_trace(state: JobFinderState, step: AgentTraceStep) -> list[AgentTraceStep]:
    return [*state.get("trace", []), step]


def _score_job(profile: CandidateProfile, job: JobPosting) -> RankedJob:
    reasons: list[str] = []
    score = 0.0

    query_terms = {term.lower() for term in profile.query.split() if term.strip()}
    job_text = " ".join([job.title, job.company, job.description, *job.skills]).lower()
    matched_terms = sorted(term for term in query_terms if term in job_text)
    if matched_terms:
        score += 0.2
        reasons.append(f"Matches search terms: {', '.join(matched_terms)}")

    skill_overlap = sorted(set(profile.skills).intersection(job.skills))
    if profile.skills:
        skill_score = len(skill_overlap) / len(profile.skills)
        score += 0.45 * skill_score
        if skill_overlap:
            reasons.append(f"Skill overlap: {', '.join(skill_overlap)}")
    else:
        score += 0.1
        reasons.append("No skill filter provided")

    if profile.experience_years >= job.experience_min:
        score += 0.15
        reasons.append(f"Experience fits {job.experience_min}+ year requirement")
    else:
        gap = job.experience_min - profile.experience_years
        score += max(0.0, 0.15 - gap * 0.05)
        reasons.append(f"Experience is {gap} year(s) below listed minimum")

    if profile.work_mode == WorkMode.any or profile.work_mode == job.work_mode:
        score += 0.1
        reasons.append(f"Work mode fits: {job.work_mode.value}")

    if profile.salary_min is None:
        score += 0.05
    elif job.salary_max is not None and job.salary_max >= profile.salary_min:
        score += 0.05
        reasons.append("Salary range can meet the requested minimum")

    if profile.location and (
        profile.location.lower() in job.location.lower()
        or profile.location.lower() == "remote"
        and job.work_mode == WorkMode.remote
    ):
        score += 0.05
        reasons.append(f"Location fits: {job.location}")

    return RankedJob(job=job, score=round(min(score, 1.0), 3), reasons=reasons)


def create_job_finder_graph(provider: JobProvider | None = None, reranker: GeminiReranker | None = None):
    settings = get_settings()
    job_provider = provider or create_job_provider(settings)

    async def search_jobs(state: JobFinderState) -> JobFinderState:
        profile = state["profile"]
        jobs = await job_provider.search(profile)
        return {
            "jobs": jobs,
            "trace": _append_trace(
                state,
                AgentTraceStep(
                    node="search_jobs",
                    summary=f"Found {len(jobs)} candidate job(s).",
                    data={"job_ids": [job.id for job in jobs]},
                ),
            ),
        }

    async def rank_jobs(state: JobFinderState) -> JobFinderState:
        profile = state["profile"]
        ranked = sorted(
            (_score_job(profile, job) for job in state.get("jobs", [])),
            key=lambda match: match.score,
            reverse=True,
        )[: profile.limit]
        if reranker is not None:
            ranked = await reranker.rerank(profile, ranked)
        return {
            "ranked_jobs": ranked,
            "trace": _append_trace(
                state,
                AgentTraceStep(
                    node="rank_jobs",
                    summary=f"Ranked top {len(ranked)} job match(es).",
                    data={"scores": {match.job.id: match.score for match in ranked}},
                ),
            ),
        }

    async def summarize(state: JobFinderState) -> JobFinderState:
        ranked = state.get("ranked_jobs", [])
        if not ranked:
            summary = "No matching jobs found. Try widening the location, work mode, or skill filters."
        else:
            top = ranked[0]
            summary = f"Best match is {top.job.title} at {top.job.company} with score {top.score:.2f}."
        return {
            "summary": summary,
            "trace": _append_trace(
                state,
                AgentTraceStep(node="summarize", summary=summary),
            ),
        }

    graph = StateGraph(JobFinderState)
    graph.add_node("search_jobs", search_jobs)
    graph.add_node("rank_jobs", rank_jobs)
    graph.add_node("summarize", summarize)
    graph.add_edge(START, "search_jobs")
    graph.add_edge("search_jobs", "rank_jobs")
    graph.add_edge("rank_jobs", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


def _create_default_reranker() -> GeminiReranker | None:
    settings = get_settings()
    if not settings.enable_gemini_rerank or not settings.gemini_api_key:
        return None
    return GeminiReranker(settings.gemini_api_key, settings.gemini_model, settings.request_timeout_seconds)


job_finder_graph = create_job_finder_graph(reranker=_create_default_reranker())


async def run_job_finder(profile: CandidateProfile) -> JobSearchResponse:
    result = await job_finder_graph.ainvoke({"profile": profile, "trace": []})
    return JobSearchResponse(
        profile=profile,
        matches=result.get("ranked_jobs", []),
        summary=result.get("summary", ""),
        trace=result.get("trace", []),
    )
