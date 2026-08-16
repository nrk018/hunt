from __future__ import annotations

from pydantic import BaseModel, Field


class ExperienceItem(BaseModel):
    title: str = ""
    company: str = ""
    years: float | None = None
    highlights: list[str] = Field(default_factory=list)


class CandidateProfileData(BaseModel):
    full_name: str = ""
    summary: str = ""
    years_experience: float | None = None
    seniority: str = ""  # intern | junior | mid | senior | lead
    target_roles: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    goals: str = ""
    search_queries: list[str] = Field(default_factory=list)

    def as_dict(self) -> dict:
        return self.model_dump()
