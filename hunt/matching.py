from __future__ import annotations

import re

from hunt.llm import extract_model, llm_available
from hunt.profile_schema import CandidateProfileData
from pydantic import BaseModel, Field

MIN_KEEP_SCORE = 58.0


class MatchJudge(BaseModel):
    score: float = Field(ge=0, le=100)
    explanation: str
    missing_skills: list[str] = Field(default_factory=list)
    role_fit: bool = True


def eligible_for_user(job, user) -> tuple[bool, str]:
    home = (user.home_country or "IN").upper()
    if job.lane == "regional":
        region = (job.region or "").upper()
        if region and region != home:
            targets = (user.prefs or {}).get("target_locations") or []
            blob = " ".join(str(t).upper() for t in targets)
            if region not in blob and home not in (job.location or "").upper():
                if home == "IN" and region != "IN":
                    return False, "Regional role is outside your home country"
        return True, ""
    if job.applicant_geo_policy in {"local_only", "unknown"}:
        return False, "Not shown as global — listing does not allow other-country applicants"
    if job.applicant_geo_policy == "country_list":
        allowed = [c.upper() for c in (job.eligible_countries or [])]
        if allowed and home not in allowed:
            return False, "Your country is not in the eligible list"
    return True, ""


def score_match(
    profile_data: dict,
    job,
    requirements: dict | None = None,
    *,
    allow_llm: bool = True,
) -> tuple[float, str, list[str]]:
    profile = CandidateProfileData.model_validate(profile_data or {})
    from hunt.filters import title_matches_seniority

    want = (profile.seniority or "").lower()
    pasted = getattr(job, "completeness", "") == "pasted" or ((getattr(job, "raw", None) or {}).get("source") == "pasted_url")
    seniority_note = ""
    if want and want != "any" and not title_matches_seniority(job.title or "", want):
        if not pasted:
            return 0.0, f"Seniority mismatch: {job.title} is not an {want} role.", []
        seniority_note = f" Title looks above {want} seniority."
    role = _role_score(profile, job.title)
    skills_s, mentioned, missing = _skill_score(profile, job, requirements)
    senior = _seniority_score(profile, job.title, job.description or "")
    domain = _domain_score(profile, f"{job.title} {job.description}")
    score = 100 * (0.42 * role + 0.38 * skills_s + 0.10 * senior + 0.10 * domain)

    if role < 0.15 and skills_s < 0.15:
        score = min(score, 35)

    explanation = _explain(job, mentioned, missing, role, profile) + seniority_note
    full_jd = getattr(job, "completeness", "full") in {"full", "pasted"}
    if allow_llm and llm_available() and full_jd and score >= 50:
        try:
            judged = _llm_judge(profile, job, score, missing)
            if judged:
                return judged
        except Exception as exc:
            print(f"[hunt match] llm judge skipped: {exc}")
    return round(min(99.0, max(0.0, score)), 1), explanation, missing


_ROLE_FAMILY = {
    "intern",
    "engineer",
    "developer",
    "swe",
    "programmer",
    "fullstack",
    "frontend",
    "backend",
    "software",
}


def _role_score(profile: CandidateProfileData, title: str) -> float:
    title_n = _norm(title)
    targets = [_norm(t) for t in (profile.target_roles + [e.title for e in profile.experience] + profile.search_queries) if t]
    if not targets:
        return 0.2
    best = 0.0
    title_fam = {w for w in title_n.replace("full stack", "fullstack").split() if w in _ROLE_FAMILY}
    for t in targets:
        if not t:
            continue
        if t in title_n or title_n in t:
            best = max(best, 1.0)
            continue
        overlap = _token_overlap(t, title_n)
        best = max(best, overlap)
        t_fam = {w for w in t.replace("full stack", "fullstack").split() if w in _ROLE_FAMILY}
        if title_fam and t_fam and title_fam & t_fam:
            best = max(best, 0.72)
        elif title_fam and t_fam:
            best = max(best, 0.55)
    return best


def _skill_score(profile, job, requirements) -> tuple[float, list[str], list[str]]:
    skills = {_norm(s) for s in profile.skills if s}
    reqs = requirements or job.requirements or {}
    must = [_norm(s) for s in (reqs.get("must_haves") or []) if s]
    text = _norm(f"{job.title} {job.description}")
    mentioned = [s for s in skills if s and s in text]
    missing = [s for s in must if s and s not in skills]
    if must:
        hit = sum(1 for s in must if s in skills or s in text)
        return hit / max(len(must), 1), mentioned, missing
    if not skills:
        return 0.0, [], missing
    denom = max(min(len(skills), 4), 1)
    score = min(1.0, len(mentioned) / denom)
    if mentioned:
        score = max(score, 0.45)
    return score, mentioned, missing


def _seniority_score(profile: CandidateProfileData, title: str, desc: str) -> float:
    want = (profile.seniority or "").lower()
    blob = f"{title} {desc}".lower()
    if not want:
        return 0.6
    if want == "intern":
        from hunt.filters import title_matches_seniority

        return 1.0 if title_matches_seniority(title, "intern") else 0.0
    if want in {"senior", "lead"} and any(w in blob for w in ("senior", "sr.", "lead", "staff")):
        return 1.0
    if want in {"junior", "mid"} and any(w in blob for w in ("principal", "staff", "director")):
        return 0.25
    return 0.7


def _domain_score(profile: CandidateProfileData, blob: str) -> float:
    if not profile.domains:
        return 0.5
    low = blob.lower()
    hits = sum(1 for d in profile.domains if d.lower() in low)
    return min(1.0, 0.4 + 0.3 * hits)


def _explain(job, mentioned, missing, role, profile) -> str:
    roles = ", ".join(profile.target_roles[:3]) or "your recent titles"
    bits = [f"This {job.company_name} {job.title} was scored against {roles}."]
    if mentioned:
        bits.append("Overlapping skills: " + ", ".join(mentioned[:8]) + ".")
    else:
        bits.append("Few of your listed skills appear in the posting.")
    if missing:
        bits.append("Missing vs must-haves: " + ", ".join(missing[:6]) + ".")
    if role < 0.3:
        bits.append("Title is a weak fit for your target roles.")
    return " ".join(bits)


def _llm_judge(profile: CandidateProfileData, job, heuristic: float, missing: list[str]) -> tuple[float, str, list[str]] | None:
    prompt = (
        f"Candidate target roles: {profile.target_roles}\n"
        f"Skills: {profile.skills[:20]}\n"
        f"Seniority: {profile.seniority} years={profile.years_experience}\n"
        f"Job: {job.company_name} — {job.title} ({job.location})\n"
        f"{(job.description or '')[:2500]}\n"
        f"Heuristic score was {heuristic}. Be strict: reject role-family mismatches."
    )
    judged = extract_model(
        "Score 0-100 how well this job fits THIS candidate. "
        "If the role family is wrong (e.g. Java SE vs frontend intern), score below 40. "
        "Explain using only resume skills and the JD. JSON via schema.",
        prompt,
        MatchJudge,
    )
    if judged is None:
        return None
    return round(judged.score, 1), judged.explanation, judged.missing_skills or missing


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", (s or "").lower()).strip()


def _token_overlap(a: str, b: str) -> float:
    ta = {w for w in a.split() if len(w) > 2}
    tb = {w for w in b.split() if len(w) > 2}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
