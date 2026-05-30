from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class WorkMode(str, Enum):
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"
    any = "any"


class CandidateProfile(BaseModel):
    query: str = Field(..., min_length=2, examples=["backend python developer"])
    location: str | None = Field(default=None, examples=["Remote", "New York"])
    skills: list[str] = Field(default_factory=list, examples=[["python", "fastapi", "postgres"]])
    company: str | None = None
    category: str | None = None
    experience_years: int = Field(default=0, ge=0, le=60)
    work_mode: WorkMode = WorkMode.any
    salary_min: int | None = Field(default=None, ge=0)
    limit: int = Field(default=5, ge=1, le=25)

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, value: list[str]) -> list[str]:
        return sorted({skill.strip().lower() for skill in value if skill.strip()})


class JobPosting(BaseModel):
    id: str
    title: str
    company: str
    location: str
    work_mode: WorkMode
    description: str
    skills: list[str] = Field(default_factory=list)
    experience_min: int = Field(default=0, ge=0)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    apply_url: str
    source: str = "sample"
    source_id: str | None = None
    posted_at: str | None = None
    job_type: str | None = None
    company_logo: str | None = None

    @field_validator("skills")
    @classmethod
    def normalize_job_skills(cls, value: list[str]) -> list[str]:
        return sorted({skill.strip().lower() for skill in value if skill.strip()})


class RankedJob(BaseModel):
    job: JobPosting
    score: float = Field(..., ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)


class AgentTraceStep(BaseModel):
    node: str
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)


class JobSearchResponse(BaseModel):
    profile: CandidateProfile
    matches: list[RankedJob]
    summary: str
    trace: list[AgentTraceStep]
    search_id: str | None = None
