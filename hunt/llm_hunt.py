"""LangChain hunt planner + ranker. Two calls per Hunt, not one per job."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from hunt.llm import extract_model, llm_available


class HuntPlan(BaseModel):
    role_titles: list[str] = Field(default_factory=list)
    title_include: list[str] = Field(default_factory=list)
    title_exclude: list[str] = Field(default_factory=list)
    why: str = ""


class RankedOpening(BaseModel):
    index: int
    score: float = Field(ge=0, le=100)
    keep: bool = True
    reason: str = ""


class HuntRank(BaseModel):
    picks: list[RankedOpening] = Field(default_factory=list)


PLAN_SYS = """You plan a job hunt from a resume and the user's extra filters.
Return role titles a recruiter would put on a posting (not a dump of the resume).
If seniority is intern or new grad, role_titles MUST include intern / internship / new grad.
NEVER return Senior, Staff, Principal, Lead, Manager, or Director titles for intern/new grad.
Do not invent companies or claim specific jobs exist."""


RANK_SYS = """You rank LIVE job openings against this candidate.
Keep a role only if a recruiter would send this person that posting.
If seniority is intern or new grad: keep=false for Senior, Sr, Staff, Principal, Lead, Manager, Director
unless the title also says Intern, Internship, or New Grad.
Bare Software Engineer / Full Stack Engineer is NOT an intern role — keep=false.
Only intern, internship, co-op, new grad, university grad, early career, graduate program titles stay.
Reject sales, recruiting, account executive.
Score 0-100. Use only the title/company/location given."""


def plan_hunt(profile: dict, filters: dict | None = None) -> HuntPlan | None:
    if not llm_available():
        return None
    return extract_model(
        PLAN_SYS,
        f"Resume profile JSON:\n{profile}\n\nUser filters JSON:\n{filters or {}}",
        HuntPlan,
    )


def rank_openings(profile: dict, filters: dict | None, jobs: list[dict[str, Any]]) -> list[RankedOpening]:
    if not llm_available() or not jobs:
        return []
    lines = []
    for i, job in enumerate(jobs):
        lines.append(
            f"{i}. {job.get('company_name')} — {job.get('title')} ({job.get('location') or 'n/a'})"
        )
    ranked = extract_model(
        RANK_SYS,
        f"Candidate:\n{ {k: profile.get(k) for k in ('target_roles','skills','seniority','years_experience','summary')} }\n"
        f"Filters:\n{filters or {}}\n\nOpenings:\n" + "\n".join(lines),
        HuntRank,
    )
    return ranked.picks if ranked else []
