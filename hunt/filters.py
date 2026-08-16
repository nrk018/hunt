from __future__ import annotations

import re
from typing import Any

# Word-boundary phrases. "intern" must not match internal / international.
_EARLY = (
    "intern",
    "internship",
    "internships",
    "co-op",
    "coop",
    "new grad",
    "new-grad",
    "new graduate",
    "university grad",
    "university graduate",
    "early career",
    "early-career",
    "entry level",
    "entry-level",
    "campus hire",
    "campus recruit",
    "graduate software",
    "graduate engineer",
    "graduate developer",
    "graduate programme",
    "graduate program",
    "grad program",
)

_SENIOR = (
    "senior",
    "sr",
    "staff",
    "principal",
    "director",
    "vp",
    "vice president",
    "head of",
    "distinguished",
    "fellow",
    "manager",
    "lead",
)

_JUNIOR = ("junior", "jr", "entry", "associate", "intern", "new grad", "early career")


def hunt_filters(user, profile_data: dict | None = None) -> dict[str, Any]:
    raw = ((user.prefs or {}).get("filters") or {}) if user else {}
    locations = _list(raw.get("locations"))
    seniority = (raw.get("seniority") or "any").lower()
    if seniority == "any" and profile_data:
        seniority = (profile_data.get("seniority") or "any").lower() or "any"
    return {
        "locations": locations,
        "seniority": seniority,
        "min_years": _num(raw.get("min_years")),
        "max_years": _num(raw.get("max_years")),
        "remote": (raw.get("remote") or "any").lower(),
        "roles": _list(raw.get("roles")),
        "keywords": _list(raw.get("keywords")),
        "exclude": _list(raw.get("exclude")),
    }


def apply_profile_overrides(profile_data: dict, filters: dict[str, Any]) -> dict:
    data = dict(profile_data or {})
    extra = filters.get("roles") or []
    if extra:
        data["target_roles"] = list(dict.fromkeys(list(data.get("target_roles") or []) + extra))
    seniority = filters.get("seniority") or "any"
    if seniority and seniority != "any":
        data["seniority"] = seniority
    if (data.get("seniority") or "").lower() == "intern":
        data["target_roles"] = _intern_roles(data.get("target_roles") or [])
    locs = filters.get("locations") or []
    if locs:
        data["locations"] = locs
    return data


def job_passes_filters(job: Any, filters: dict[str, Any]) -> bool:
    title = _text(getattr(job, "title", None) or (job.get("title") if isinstance(job, dict) else ""))
    loc = _text(getattr(job, "location", None) or (job.get("location") if isinstance(job, dict) else ""))
    desc = _text(getattr(job, "description", None) or (job.get("description") if isinstance(job, dict) else ""))
    blob = f"{title} {loc} {desc}"

    # Exclude/keywords on the title only. JDs mention "senior" / "lead" all the time.
    for word in filters.get("exclude") or []:
        if word and word in title:
            return False

    keywords = filters.get("keywords") or []
    seniority = filters.get("seniority") or "any"
    if keywords and seniority != "intern" and not any(k in title or k in loc for k in keywords):
        return False

    remote = filters.get("remote") or "any"
    remote_hit = any(w in blob for w in ("remote", "work from home", "wfh", "anywhere"))
    if remote == "remote" and not remote_hit:
        return False
    if remote == "onsite" and remote_hit:
        return False

    if seniority != "any" and not title_matches_seniority(title, seniority):
        return False

    locations = filters.get("locations") or []
    # Intern/new-grad openings are mostly US. Location is a sort preference, not a hard cut.
    if locations and seniority != "intern":
        if not any(loc_token in loc or loc_token in blob for loc_token in locations):
            if remote == "remote" and remote_hit:
                return True
            return False

    years = _years_in_title(title)
    min_y = filters.get("min_years")
    max_y = filters.get("max_years")
    if seniority == "intern" and max_y is None:
        max_y = 2
    if years is not None:
        if min_y is not None and years < min_y:
            return False
        if max_y is not None and years > max_y:
            return False
    return True


def title_matches_seniority(title: str, seniority: str) -> bool:
    t = _text(title)
    if not t or seniority in {"", "any"}:
        return True
    early = _phrase_hit(t, _EARLY)
    senior = _phrase_hit(t, _SENIOR)
    if seniority == "intern":
        if not early:
            return False
        # Senior Intern / New Grad is fine. Senior Software Engineer is not.
        if senior and not _phrase_hit(t, ("intern", "internship", "new grad", "new-grad", "new graduate")):
            return False
        return True
    if seniority == "junior":
        if senior and not early:
            return False
        return True
    if seniority == "mid":
        return not early and not _phrase_hit(t, ("principal", "staff", "director", "vp", "distinguished"))
    if seniority == "senior":
        return _phrase_hit(t, ("senior", "sr", "staff", "lead", "principal"))
    if seniority == "lead":
        return _phrase_hit(t, ("lead", "staff", "principal", "manager", "head of"))
    return True


def location_boost(job: Any, filters: dict[str, Any]) -> float:
    locations = filters.get("locations") or []
    if not locations:
        return 0.0
    loc = _text(getattr(job, "location", None) or (job.get("location") if isinstance(job, dict) else ""))
    title = _text(getattr(job, "title", None) or (job.get("title") if isinstance(job, dict) else ""))
    blob = f"{title} {loc}"
    return 20.0 if any(token in blob for token in locations) else 0.0


_TECH_INTERN = (
    "software",
    "engineer",
    "developer",
    "sde",
    "swe",
    "full stack",
    "fullstack",
    "frontend",
    "front end",
    "backend",
    "back end",
    "data",
    "machine learning",
    "security",
    "research",
    "android",
    "ios",
    "web",
    "python",
    "java",
    "react",
    "platform",
    "infrastructure",
    "sre",
    "devops",
    "quant",
    "product manager",
    "product management",
    "ux",
    "ui",
)

_NON_TECH_INTERN = (
    "accounting",
    "marketing",
    "sales",
    "recruit",
    "finance",
    "legal",
    "counsel",
    "human resources",
    "people operations",
    "operations associate",
    "account executive",
    "abm",
)


def intern_function_ok(title: str) -> bool:
    t = _text(title)
    if any(w in t for w in _NON_TECH_INTERN) and not any(w in t for w in ("software", "engineer", "developer")):
        return False
    return any(w in t for w in _TECH_INTERN)


def _intern_roles(roles: list[str]) -> list[str]:
    out: list[str] = []
    for role in roles:
        low = role.lower()
        if _phrase_hit(low, _SENIOR) and not _phrase_hit(low, ("intern", "new grad", "internship")):
            continue
        if "intern" in low or "new grad" in low:
            out.append(role)
        elif any(w in low for w in ("full stack", "fullstack", "frontend", "backend", "software", "sde", "swe", "developer", "engineer")):
            out.append(role if "intern" in low else f"{role} intern")
    if not out:
        out = ["software engineering intern", "full stack intern", "new grad software engineer"]
    return list(dict.fromkeys(out))


def _phrase_hit(text: str, phrases: tuple[str, ...]) -> bool:
    for phrase in phrases:
        if " " in phrase or "-" in phrase:
            if phrase in text:
                return True
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text):
            return True
    return False


def _years_in_title(title: str) -> float | None:
    m = re.search(r"(\d+)\s*\+?\s*(?:years|yrs|year)", title)
    if m:
        return float(m.group(1))
    return None


def _list(value: Any) -> list[str]:
    if isinstance(value, str):
        parts = [p.strip().lower() for p in value.split(",") if p.strip()]
        return parts
    if isinstance(value, list):
        return [str(v).strip().lower() for v in value if str(v).strip()]
    return []


def _num(value: Any) -> float | None:
    if value in (None, "", False):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:
    return str(value or "").lower()
