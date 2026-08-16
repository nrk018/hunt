from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session as DB

from hunt.adapters import company_key, role_key, search_broker
from hunt.llm import structured_extract
from hunt.models import CompanyRoleIntel, utcnow

INTERVIEW_SITES = {
    "ambitionbox.com": "public",
    "geeksforgeeks.org": "public",
    "interviewbit.com": "public",
    "reddit.com": "public",
    "leetcode.com": "public",
    "glassdoor.com": "locked",
    "teamblind.com": "locked",
    "levels.fyi": "locked",
}


def cached_intel(db: DB, company: str, title: str) -> CompanyRoleIntel | None:
    ck, rk = company_key(company), role_key(title)
    return (
        db.query(CompanyRoleIntel)
        .filter(CompanyRoleIntel.company_key == ck, CompanyRoleIntel.role_key == rk)
        .one_or_none()
    )


def get_or_research(db: DB, company: str, title: str, force: bool = False) -> CompanyRoleIntel:
    ck, rk = company_key(company), role_key(title)
    row = (
        db.query(CompanyRoleIntel)
        .filter(CompanyRoleIntel.company_key == ck, CompanyRoleIntel.role_key == rk)
        .one_or_none()
    )
    stale = True
    if row and not force:
        stale = utcnow() - row.refreshed_at > timedelta(days=7)
    if row and not stale:
        return row
    hits = []
    query = f"{company} {title} interview experience"
    for site, kind in INTERVIEW_SITES.items():
        found = search_broker(query, site=site, count=5)
        for h in found:
            hits.append(
                {
                    "site": site,
                    "title": h.get("title"),
                    "url": h.get("url"),
                    "snippet": h.get("snippet"),
                    "kind": "locked_link" if kind == "locked" or h.get("locked") else "search_snippet",
                }
            )
    brief_obj = structured_extract(
        "Summarize how people described clearing this company's interview. Cite only the snippets. JSON.",
        f"{company} {title}\n" + "\n".join(f"{h['site']}: {h.get('snippet')}" for h in hits[:12]),
        '{"brief":"","process":[],"questions":[],"difficulty":""}',
    ) or {
        "brief": (
            f"Public writeups and indexed snippets for {company} {title}. "
            "Login-walled reviews (Glassdoor, Blind) are linked so you can open them in your account."
        ),
        "process": ["Online assessment / coding", "Technical interviews", "HR / hiring manager"],
        "questions": [],
        "difficulty": "varies",
    }
    if row is None:
        row = CompanyRoleIntel(company_key=ck, role_key=rk)
        db.add(row)
    row.brief = brief_obj.get("brief") or ""
    row.process = brief_obj.get("process") or []
    row.questions = brief_obj.get("questions") or []
    row.difficulty = brief_obj.get("difficulty") or ""
    row.hits = hits
    row.refreshed_at = utcnow()
    db.flush()
    return row
