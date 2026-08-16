from __future__ import annotations

import io
import re

from hunt.llm import extract_model, llm_available
from hunt.profile_schema import CandidateProfileData, ExperienceItem

PARSE_SYSTEM = """You are Hunt's resume analyst.
Extract a structured candidate profile from the resume text only. Do not invent employers, degrees, or skills.
Infer target_roles from the most recent titles and strongest skills (2-5 role names a recruiter would search).
If the person is an intern or new grad, target_roles must be intern/new-grad titles only — never Senior, Staff, Lead, or Principal.
Infer seniority from years and titles (intern/junior/mid/senior/lead). Intern wins over a "lead" project title.
Infer domains such as backend, frontend, data, mobile, devops, qa, product, design.
Build 3-6 search_queries a job board would use, like "backend python engineer bengaluru" — include city if present.
Keep skills as canonical lowercase tokens (react, python, spring boot)."""


def save_resume(user_id: str, filename: str, data: bytes) -> str:
    from hunt.storage import save_resume_bytes

    return save_resume_bytes(user_id, filename, data)


def extract_text(filename: str, data: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if lower.endswith(".docx"):
        import docx

        doc = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    return data.decode("utf-8", errors="ignore")


def parse_profile(text: str) -> dict:
    parsed = extract_model(PARSE_SYSTEM, text, CandidateProfileData)
    if parsed and (parsed.skills or parsed.target_roles or parsed.experience):
        if (parsed.seniority or "").lower() == "intern":
            from hunt.filters import _intern_roles

            parsed.target_roles = _intern_roles(parsed.target_roles)
        if not parsed.search_queries:
            parsed.search_queries = _queries_from(parsed)
        return parsed.as_dict()
    return _heuristic_profile(text).as_dict()


def _queries_from(p: CandidateProfileData) -> list[str]:
    loc = " ".join(p.locations[:1])
    roles = p.target_roles[:3] or [e.title for e in p.experience[:2] if e.title]
    skills = " ".join(p.skills[:3])
    out = []
    for role in roles:
        q = " ".join(x for x in (role, skills, loc) if x).strip()
        if q:
            out.append(q)
    return out[:6]


def _heuristic_profile(text: str) -> CandidateProfileData:
    low = text.lower()
    skills = [s for s in _SKILL_BANK if s in low]
    titles = _titles(text)
    years = _years(low)
    seniority = _seniority(low, years, titles)
    domains = [d for d, keys in _DOMAINS.items() if any(k in low for k in keys)]
    locations = [c for c in _CITIES if c in low]
    p = CandidateProfileData(
        summary=text[:280].strip(),
        years_experience=years,
        seniority=seniority,
        target_roles=titles[:4],
        skills=skills,
        domains=domains,
        locations=locations,
        goals="",
        experience=[ExperienceItem(title=t) for t in titles[:3]],
    )
    p.search_queries = _queries_from(p)
    return p


def _titles(text: str) -> list[str]:
    found: list[str] = []
    for pat in _TITLE_RE:
        for m in pat.findall(text):
            t = re.sub(r"\s+", " ", m).strip()
            if t and t.lower() not in {x.lower() for x in found}:
                found.append(t)
    return found[:6]


def _years(low: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*years?", low)
    return float(m.group(1)) if m else None


def _seniority(low: str, years: float | None, titles: list[str]) -> str:
    blob = low + " " + " ".join(titles).lower()
    if "intern" in blob or "campus" in blob:
        return "intern"
    if any(w in blob for w in ("lead", "principal", "staff", "architect")):
        return "lead"
    if "senior" in blob or "sr." in blob or (years and years >= 5):
        return "senior"
    if years and years <= 2:
        return "junior"
    return "mid" if titles or years else ""


_TITLE_RE = [
    re.compile(
        r"(?i)\b((?:senior |sr\.? |junior |jr\.? |staff |lead |principal )?"
        r"(?:software|backend|frontend|full[- ]?stack|data|android|ios|devops|ml|machine learning|qa|sdet|system|java|python|react)?"
        r"\s?(?:engineer|developer|analyst|scientist|intern|consultant|associate))\b"
    ),
    re.compile(r"(?i)\b(sde(?:[- ]?[123i]+)?|software development engineer)\b"),
]

_CITIES = [
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "chennai",
    "mumbai",
    "delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "remote",
]

_DOMAINS = {
    "backend": ["backend", "api", "django", "fastapi", "spring", "java", "golang"],
    "frontend": ["frontend", "react", "next.js", "angular", "vue"],
    "data": ["data scientist", "data engineer", "machine learning", "ml ", "pandas"],
    "mobile": ["android", "ios", "flutter", "react native"],
    "devops": ["devops", "kubernetes", "sre", "terraform"],
}

_SKILL_BANK = [
    "python",
    "java",
    "javascript",
    "typescript",
    "react",
    "next.js",
    "node",
    "sql",
    "postgresql",
    "mongodb",
    "aws",
    "azure",
    "gcp",
    "docker",
    "kubernetes",
    "golang",
    "c++",
    "machine learning",
    "pytorch",
    "tensorflow",
    "langchain",
    "fastapi",
    "django",
    "flask",
    "spring",
    "spring boot",
    "hibernate",
    "excel",
    "figma",
    "swift",
    "kotlin",
]
