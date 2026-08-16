from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from api.deps import csrf_guard, current_user, db_dep
from hunt.llm import embed_texts
from hunt.models import CandidateProfile, Resume, User
from hunt.graphs import run_resume_graph
from hunt.resume import extract_text, save_resume

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.get("/me")
def my_profile(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    profile = (
        db.query(CandidateProfile)
        .filter(CandidateProfile.user_id == user.id, CandidateProfile.is_active.is_(True))
        .order_by(CandidateProfile.version.desc())
        .first()
    )
    resume = (
        db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.created_at.desc()).first()
    )
    return {
        "profile": profile.data if profile else None,
        "version": profile.version if profile else 0,
        "filename": resume.filename if resume else None,
    }


@router.post("/upload", dependencies=[Depends(csrf_guard)])
async def upload(
    file: UploadFile = File(...),
    db: Session = Depends(db_dep),
    user: User = Depends(current_user),
):
    if not file.filename:
        raise HTTPException(400, "Missing filename")
    data = await file.read()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "File too large")
    path = save_resume(str(user.id), file.filename, data)
    text = extract_text(file.filename, data)
    parsed = run_resume_graph(text)
    resume = Resume(
        user_id=user.id,
        filename=file.filename,
        storage_path=path,
        extracted_text=text,
    )
    db.add(resume)
    db.flush()
    db.query(CandidateProfile).filter(CandidateProfile.user_id == user.id).update(
        {CandidateProfile.is_active: False}
    )
    last = (
        db.query(CandidateProfile)
        .filter(CandidateProfile.user_id == user.id)
        .order_by(CandidateProfile.version.desc())
        .first()
    )
    version = (last.version + 1) if last else 1
    vectors = embed_texts([" ".join(parsed.get("skills") or []) + " " + (parsed.get("summary") or "")])
    profile = CandidateProfile(
        user_id=user.id,
        resume_id=resume.id,
        version=version,
        data=parsed,
        embedding=vectors[0] if vectors else None,
        is_active=True,
    )
    db.add(profile)
    prefs = dict(user.prefs or {})
    if parsed.get("target_roles"):
        prefs["target_roles"] = parsed["target_roles"]
    if parsed.get("locations"):
        prefs["target_locations"] = parsed["locations"]
    user.prefs = prefs
    from hunt.llm import llm_available

    return {
        "profile": parsed,
        "version": version,
        "filename": file.filename,
        "parser": "langchain" if llm_available() else "heuristic",
    }
