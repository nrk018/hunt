from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import csrf_guard, current_user, db_dep
from hunt.adapters import board_urls
from hunt.filters import hunt_filters, job_passes_filters
from hunt.hunt_run import active_profile, run_hunt_for_user
from hunt.interview import cached_intel, get_or_research
from hunt.models import Application, Company, CompanyWatchlist, JobListing, Match, Notification, User
from hunt.paste_job import PasteError, is_pasted, score_pasted_url
from hunt.quota import Paywall, consume_search, quota_snapshot

router = APIRouter(tags=["app"])


class WatchIn(BaseModel):
    company_id: str


class StageIn(BaseModel):
    job_id: str
    stage: str
    notes: str = ""


class PasteIn(BaseModel):
    url: str
    text: str = ""
    title: str = ""
    company_name: str = ""
    location: str = ""
    company_info: dict = {}


@router.get("/jobs")
def list_jobs(
    lane: str | None = Query(default=None),
    db: Session = Depends(db_dep),
    user: User = Depends(current_user),
):
    q = (
        db.query(Match)
        .filter(Match.user_id == user.id)
        .order_by(Match.score.desc())
    )
    rows = q.limit(200).all()
    profile = active_profile(db, user.id)
    filters = hunt_filters(user, profile.data if profile else None)
    out = []
    for m in rows:
        job = m.job
        if job is None or not job.is_active:
            continue
        pasted = is_pasted(job)
        if not pasted and (job.completeness == "search_snippet" or (job.raw or {}).get("locked")):
            continue
        if not pasted and lane and job.lane != lane:
            continue
        if not pasted and not job_passes_filters(job, filters):
            continue
        if not pasted and (m.score or 0) < 58:
            continue
        out.append(_job_out(job, m))
    out.sort(key=lambda j: (not j.get("pasted"), -(j.get("score") or 0)))
    return out


@router.post("/jobs/paste", dependencies=[Depends(csrf_guard)])
def paste_job(body: PasteIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    profile = active_profile(db, user.id)
    if profile is None or not _profile_has_signal(profile.data):
        raise HTTPException(400, {"code": "no_profile", "message": "Upload a resume first."})
    snap = quota_snapshot(db, user)
    if snap["sub_remaining"] + snap["free_remaining"] + snap["credits"] <= 0:
        raise Paywall(snap)
    try:
        match = score_pasted_url(
            db,
            user,
            profile,
            body.url,
            body.text,
            title=body.title,
            company_name=body.company_name,
            location=body.location,
            company_info=body.company_info,
        )
    except PasteError as exc:
        raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc
    except Exception as exc:
        print(f"[paste] failed: {exc}")
        raise HTTPException(500, {"code": "paste_failed", "message": "Could not score that posting."}) from exc
    quota = consume_search(db, user, "paste_job")
    job = match.job
    return {"quota": quota, "job": _job_out(job, match)}


@router.get("/open-boards")
def open_boards(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    profile = active_profile(db, user.id)
    data = (profile.data if profile else {}) or {}
    query = ""
    for q in data.get("search_queries") or []:
        if q:
            query = q
            break
    if not query:
        roles = data.get("target_roles") or []
        skills = data.get("skills") or []
        query = " ".join(x for x in ((roles[:1] or ["software intern"]) + skills[:2]) if x)
    links = board_urls(query)
    preferred = (
        "linkedin.com",
        "naukri.com",
        "internshala.com",
        "wellfound.com",
        "indeed.co.in",
        "hirist.tech",
        "cutshort.io",
    )
    return {
        "query": query,
        "boards": [{"host": host, "url": links[host]} for host in preferred if host in links],
    }


@router.get("/jobs/{job_id}")
def job_detail(job_id: str, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    job = db.get(JobListing, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    match = db.query(Match).filter(Match.user_id == user.id, Match.job_id == job.id).one_or_none()
    intel = cached_intel(db, job.company_name, job.title)
    return {
        **_job_out(job, match),
        "description": job.description,
        "requirements": job.requirements,
        "company_info": (job.raw or {}).get("company_info") or {},
        "extra_apply_urls": job.extra_apply_urls,
        "interview": {
            "brief": intel.brief if intel else "Refresh to pull public interview notes for this role.",
            "process": intel.process if intel else [],
            "questions": intel.questions if intel else [],
            "difficulty": intel.difficulty if intel else "",
            "hits": intel.hits if intel else [],
        },
    }


def _profile_has_signal(data: dict | None) -> bool:
    data = data or {}
    return bool(data.get("skills") or data.get("target_roles") or data.get("experience"))


@router.post("/hunt", dependencies=[Depends(csrf_guard)])
def trigger_hunt(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    profile = active_profile(db, user.id)
    if profile is None or not _profile_has_signal(profile.data):
        return {
            "quota": quota_snapshot(db, user),
            "matched": 0,
            "reason": "no_profile",
            "hint": "Upload a resume first. Hunt only keeps roles that fit your titles and skills.",
        }
    quota = consume_search(db, user, "hunt_run")
    try:
        matches = run_hunt_for_user(db, user)
    except Exception as exc:
        print(f"[hunt] failed: {exc}")
        raise HTTPException(500, "Hunt failed while building matches. Try again.") from exc
    if matches:
        return {
            "quota": quota,
            "matched": len(matches),
            "reason": "ok",
            "hint": None,
            "sources": "Public Greenhouse, Lever, and Ashby boards (no API key).",
        }
    return {
        "quota": quota,
        "matched": 0,
        "reason": "no_matches",
        "hint": "No intern/new-grad software openings matched after filters. Clear location and must-include keywords, set Experience to Intern / new grad, then Hunt again.",
        "sources": "Public Greenhouse, Lever, and Ashby boards (no API key).",
    }


@router.post("/jobs/{job_id}/interview", dependencies=[Depends(csrf_guard)])
def refresh_interview(job_id: str, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    job = db.get(JobListing, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    quota = consume_search(db, user, "interview_brief")
    try:
        intel = get_or_research(db, job.company_name, job.title, force=True)
    except Exception as exc:
        print(f"[interview] failed: {exc}")
        raise HTTPException(502, {"code": "intel_failed", "message": "Could not refresh interview notes."}) from exc
    return {
        "quota": quota,
        "interview": {
            "brief": intel.brief,
            "process": intel.process,
            "questions": intel.questions,
            "difficulty": intel.difficulty,
            "hits": intel.hits,
        },
    }


@router.get("/companies")
def companies(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    rows = db.query(Company).order_by(Company.name).all()
    watched = {
        str(w.company_id)
        for w in db.query(CompanyWatchlist).filter(CompanyWatchlist.user_id == user.id).all()
    }
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "career_url": c.career_url,
            "ats_kind": c.ats_kind,
            "region": c.default_region,
            "watched": str(c.id) in watched,
        }
        for c in rows
    ]


@router.post("/companies/watch", dependencies=[Depends(csrf_guard)])
def watch(body: WatchIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    existing = (
        db.query(CompanyWatchlist)
        .filter(
            CompanyWatchlist.user_id == user.id,
            CompanyWatchlist.company_id == uuid.UUID(body.company_id),
        )
        .one_or_none()
    )
    if existing:
        db.delete(existing)
        return {"watched": False}
    db.add(CompanyWatchlist(user_id=user.id, company_id=uuid.UUID(body.company_id)))
    return {"watched": True}


@router.get("/pipeline")
def pipeline(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    rows = db.query(Application).filter(Application.user_id == user.id).all()
    return [
        {
            "id": str(a.id),
            "job_id": str(a.job_id),
            "stage": a.stage,
            "notes": a.notes,
            "title": a.job.title if a.job else "",
            "company": a.job.company_name if a.job else "",
            "score": None,
        }
        for a in rows
    ]


@router.post("/pipeline", dependencies=[Depends(csrf_guard)])
def set_stage(body: StageIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    job = db.get(JobListing, body.job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    row = (
        db.query(Application)
        .filter(Application.user_id == user.id, Application.job_id == job.id)
        .one_or_none()
    )
    if row is None:
        row = Application(user_id=user.id, job_id=job.id, history=[])
        db.add(row)
    row.stage = body.stage
    if body.notes:
        row.notes = body.notes
    hist = list(row.history or [])
    hist.append({"stage": body.stage})
    row.history = hist
    return {"ok": True, "stage": row.stage}


@router.get("/notifications")
def notifications(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": str(n.id),
            "title": n.title,
            "body": n.body,
            "job_id": str(n.job_id) if n.job_id else None,
            "read": n.read_at is not None,
        }
        for n in rows
    ]


@router.get("/quota")
def quota(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    return quota_snapshot(db, user)


def _job_out(job: JobListing, match: Match | None) -> dict:
    return {
        "id": str(job.id),
        "title": job.title,
        "company": job.company_name,
        "location": job.location,
        "lane": job.lane,
        "region": job.region,
        "apply_url": job.apply_url,
        "career_url": job.career_url,
        "completeness": job.completeness,
        "verification": job.verification,
        "geo_policy": job.applicant_geo_policy,
        "score": match.score if match else None,
        "explanation": match.explanation if match else None,
        "missing_skills": match.missing_skills if match else [],
        "eligible": match.eligible if match else True,
        "pasted": is_pasted(job),
        "company_info": (job.raw or {}).get("company_info") or {},
    }
