from __future__ import annotations

from typing import TypedDict

from sqlalchemy.orm import Session as DB

from hunt.ats import fetch_matching_jobs
from hunt.filters import hunt_filters, job_passes_filters, title_matches_seniority
from hunt.ingest import bulk_upsert_links
from hunt.llm_hunt import rank_openings
from hunt.matching import MIN_KEEP_SCORE, eligible_for_user, score_match
from hunt.models import CandidateProfile, Match, User
from hunt.paste_job import is_pasted


class HuntState(TypedDict, total=False):
    queries: list[str]
    discovered: int
    kept: int


def active_profile(db: DB, user_id) -> CandidateProfile | None:
    return (
        db.query(CandidateProfile)
        .filter(CandidateProfile.user_id == user_id, CandidateProfile.is_active.is_(True))
        .order_by(CandidateProfile.version.desc())
        .first()
    )


def discover_for_profile(db: DB, user: User, data: dict) -> list:
    filters = hunt_filters(user, data)
    items = fetch_matching_jobs(data, filters=filters)
    return bulk_upsert_links(db, items) if items else []


def run_hunt_for_user(db: DB, user: User) -> list[Match]:
    profile = active_profile(db, user.id)
    if profile is None:
        return []
    data = profile.data or {}
    if not data.get("skills") and not data.get("target_roles") and not data.get("experience"):
        return []
    for old in db.query(Match).filter(Match.user_id == user.id).all():
        if not is_pasted(old.job):
            db.delete(old)
    db.flush()
    jobs = discover_for_profile(db, user, data)
    job_ids = [job.id for job in jobs]
    existing_rows = (
        {
            m.job_id: m
            for m in db.query(Match).filter(Match.user_id == user.id, Match.job_id.in_(job_ids)).all()
        }
        if job_ids
        else {}
    )
    filters = hunt_filters(user, data)
    llm_rank = {
        p.index: p
        for p in rank_openings(
            data,
            filters,
            [
                {"title": j.title, "company_name": j.company_name, "location": j.location}
                for j in jobs[:40]
            ],
        )
    }
    kept: list[Match] = []
    for i, job in enumerate(jobs):
        ok, reason = eligible_for_user(job, user)
        score, explanation, missing = score_match(data, job, job.requirements, allow_llm=False)
        if not job_passes_filters(job, filters):
            continue
        if not title_matches_seniority(job.title or "", filters.get("seniority") or "any"):
            continue
        if job.completeness == "search_snippet" or (job.raw or {}).get("locked"):
            continue
        pick = llm_rank.get(i)
        intern_title = title_matches_seniority(job.title or "", "intern")
        if pick is not None and pick.keep:
            score = pick.score
            explanation = pick.reason or explanation
        elif pick is not None and not pick.keep and not intern_title:
            continue
        if job.completeness == "official_api":
            score = max(score, 68.0)
            explanation = explanation or f"Live opening at {job.company_name}: {job.title}."
        elif score < MIN_KEEP_SCORE:
            continue
        existing = existing_rows.get(job.id)
        if existing is None:
            existing = Match(user_id=user.id, job_id=job.id, profile_id=profile.id)
            db.add(existing)
        existing.profile_id = profile.id
        existing.score = score
        existing.eligible = ok
        existing.ineligible_reason = reason
        existing.explanation = explanation
        existing.missing_skills = missing
        kept.append(existing)
    db.flush()
    return kept
