"""Public ATS job lists. Official APIs only — no login bypass."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import httpx

from hunt.adapters import infer_geo_policy
from hunt.filters import title_matches_seniority
from hunt.matching import _norm, _role_score
from hunt.profile_schema import CandidateProfileData

# (display name, ats, board slug)
ATS_BOARDS: list[tuple[str, str, str]] = [
    ("Stripe", "greenhouse", "stripe"),
    ("Airbnb", "greenhouse", "airbnb"),
    ("Datadog", "greenhouse", "datadog"),
    ("Figma", "greenhouse", "figma"),
    ("Discord", "greenhouse", "discord"),
    ("Cloudflare", "greenhouse", "cloudflare"),
    ("GitLab", "greenhouse", "gitlab"),
    ("OpenAI", "greenhouse", "openai"),
    ("Anthropic", "greenhouse", "anthropic"),
    ("Dropbox", "greenhouse", "dropbox"),
    ("MongoDB", "greenhouse", "mongodb"),
    ("Elastic", "greenhouse", "elastic"),
    ("Twilio", "greenhouse", "twilio"),
    ("GitHub", "greenhouse", "github"),
    ("Notion", "greenhouse", "notion"),
    ("Plaid", "greenhouse", "plaid"),
    ("Coinbase", "greenhouse", "coinbase"),
    ("DoorDash", "greenhouse", "doordash"),
    ("Instacart", "greenhouse", "instacart"),
    ("Pinterest", "greenhouse", "pinterest"),
    ("Lyft", "greenhouse", "lyft"),
    ("HashiCorp", "greenhouse", "hashicorp"),
    ("Databricks", "greenhouse", "databricks"),
    ("Okta", "greenhouse", "okta"),
    ("Zoom", "greenhouse", "zoom"),
    ("Box", "greenhouse", "boxinc"),
    ("HubSpot", "greenhouse", "hubspot"),
    ("Zendesk", "greenhouse", "zendesk"),
    ("Intercom", "greenhouse", "intercom"),
    ("Sentry", "greenhouse", "sentry"),
    ("Vercel", "greenhouse", "vercel"),
    ("DigitalOcean", "greenhouse", "digitalocean"),
    ("Grafana", "greenhouse", "grafanalabs"),
    ("Postman", "greenhouse", "postman"),
    ("Razorpay", "greenhouse", "razorpay"),
    ("BrowserStack", "greenhouse", "browserstack"),
    ("Chargebee", "greenhouse", "chargebee"),
    ("Hasura", "greenhouse", "hasura"),
    ("Freshworks", "greenhouse", "freshworks"),
    ("CRED", "greenhouse", "cred"),
    ("Meesho", "greenhouse", "meesho"),
    ("Palantir", "lever", "palantir"),
    ("Netflix", "lever", "netflix"),
    ("Twitch", "lever", "twitch"),
    ("Canva", "lever", "canva"),
    ("Shopify", "lever", "shopify"),
    ("Spotify", "lever", "spotify"),
    ("Atlassian", "lever", "atlassian"),
    ("Linear", "ashby", "linear"),
    ("Ramp", "ashby", "ramp"),
    ("Mercury", "ashby", "mercury"),
    ("Rippling", "ashby", "rippling"),
]


def fetch_matching_jobs(
    profile_data: dict,
    limit: int = 80,
    filters: dict | None = None,
    extra_roles: list[str] | None = None,
    extra_exclude: list[str] | None = None,
) -> list[dict[str, Any]]:
    from hunt.filters import apply_profile_overrides, job_passes_filters

    profile_data = apply_profile_overrides(profile_data, filters or {})
    if extra_roles:
        merged = list(dict.fromkeys(list(profile_data.get("target_roles") or []) + extra_roles))
        if (profile_data.get("seniority") or "").lower() == "intern":
            from hunt.filters import _intern_roles

            merged = _intern_roles(merged)
        profile_data["target_roles"] = merged
    profile = CandidateProfileData.model_validate(profile_data or {})
    found: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = {
            pool.submit(_list_board, kind, slug, name): name for name, kind, slug in ATS_BOARDS
        }
        for fut in as_completed(futs):
            try:
                found.extend(fut.result() or [])
            except Exception:
                continue
    from hunt.filters import intern_function_ok, location_boost

    intern = (profile.seniority or "").lower() == "intern"
    scored: list[dict[str, Any]] = []
    for job in found:
        title = job.get("title") or ""
        if extra_exclude and any(w and w.lower() in title.lower() for w in extra_exclude):
            if intern and title_matches_seniority(title, "intern"):
                pass
            else:
                continue
        if filters and not job_passes_filters(job, filters):
            continue
        if not _title_fits(profile, title):
            continue
        if intern and not intern_function_ok(title):
            continue
        score, _, _ = _quick_score(profile, title)
        if not intern and score < 40:
            continue
        job["company_name"] = job.get("company_name") or ""
        job["_score"] = score + location_boost(job, filters or {})
        scored.append(job)
    scored.sort(key=lambda j: j.get("_score") or 0, reverse=True)
    matched: list[dict[str, Any]] = []
    per_company: dict[str, int] = {}
    cap = 8 if intern else 3
    for job in scored:
        company = job.get("company_name") or ""
        if per_company.get(company, 0) >= cap:
            continue
        per_company[company] = per_company.get(company, 0) + 1
        job.pop("_score", None)
        matched.append(job)
        if len(matched) >= limit:
            break
    return matched


def _list_board(kind: str, slug: str, name: str) -> list[dict[str, Any]]:
    if kind == "greenhouse":
        return _greenhouse(slug, name)
    if kind == "lever":
        return _lever(slug, name)
    if kind == "ashby":
        return _ashby(slug, name)
    return []


def _greenhouse(slug: str, name: str) -> list[dict[str, Any]]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    with httpx.Client(timeout=5, follow_redirects=True) as client:
        r = client.get(url)
        if r.status_code >= 400:
            return []
        jobs = r.json().get("jobs") or []
    out = []
    for job in jobs:
        loc = (job.get("location") or {}).get("name") or ""
        title = job.get("title") or ""
        apply = job.get("absolute_url") or ""
        if not title or not apply:
            continue
        lane, policy, countries = infer_geo_policy(loc, title)
        out.append(
            {
                "title": title,
                "company_name": name,
                "location": loc,
                "description": title,
                "apply_url": apply,
                "career_url": apply,
                "lane": lane,
                "applicant_geo_policy": policy,
                "eligible_countries": countries,
                "completeness": "official_api",
                "raw": {"ats": "greenhouse", "id": job.get("id")},
            }
        )
    return out


def _lever(slug: str, name: str) -> list[dict[str, Any]]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    with httpx.Client(timeout=5, follow_redirects=True) as client:
        r = client.get(url)
        if r.status_code >= 400:
            return []
        jobs = r.json() or []
    out = []
    for job in jobs:
        loc = (job.get("categories") or {}).get("location") or ""
        title = job.get("text") or ""
        apply = job.get("hostedUrl") or job.get("applyUrl") or ""
        if not title or not apply:
            continue
        lane, policy, countries = infer_geo_policy(loc, title)
        out.append(
            {
                "title": title,
                "company_name": name,
                "location": loc,
                "description": (job.get("descriptionPlain") or title)[:2000],
                "apply_url": apply,
                "career_url": apply,
                "lane": lane,
                "applicant_geo_policy": policy,
                "eligible_countries": countries,
                "completeness": "official_api",
                "raw": {"ats": "lever", "id": job.get("id")},
            }
        )
    return out


def _ashby(slug: str, name: str) -> list[dict[str, Any]]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    with httpx.Client(timeout=5, follow_redirects=True) as client:
        r = client.get(url)
        if r.status_code >= 400:
            return []
        jobs = r.json().get("jobs") or []
    out = []
    for job in jobs:
        loc = job.get("location") or ""
        if isinstance(loc, dict):
            loc = loc.get("name") or ""
        title = job.get("title") or ""
        apply = job.get("jobUrl") or job.get("applyUrl") or ""
        if not title or not apply:
            continue
        lane, policy, countries = infer_geo_policy(str(loc), title)
        out.append(
            {
                "title": title,
                "company_name": name,
                "location": str(loc),
                "description": title,
                "apply_url": apply,
                "career_url": apply,
                "lane": lane,
                "applicant_geo_policy": policy,
                "eligible_countries": countries,
                "completeness": "official_api",
                "raw": {"ats": "ashby", "id": job.get("id")},
            }
        )
    return out


_DEV_WORDS = (
    "intern",
    "internship",
    "university",
    "new grad",
    "graduate",
    "campus",
    "full stack",
    "fullstack",
    "frontend",
    "front end",
    "backend",
    "back end",
    "software engineer",
    "software developer",
    "sde",
    "swe",
    "web developer",
    "react",
    "node",
    "python",
    "javascript",
)


def _title_fits(profile: CandidateProfileData, title: str) -> bool:
    from hunt.filters import title_matches_seniority

    title_n = _norm(title)
    if not title_n:
        return False
    seniority = (profile.seniority or "").lower()
    if seniority and not title_matches_seniority(title, seniority):
        return False
    if seniority == "intern":
        from hunt.filters import intern_function_ok

        return intern_function_ok(title)
    needles = [_norm(t) for t in profile.target_roles if t]
    if any(n and n in title_n for n in needles):
        return True
    return any(w in title_n for w in _DEV_WORDS)


def _quick_score(profile: CandidateProfileData, title: str) -> tuple[float, str, list[str]]:
    role = _role_score(profile, title)
    title_n = _norm(title)
    if any(w in title_n for w in ("intern", "internship", "university", "new grad")):
        role = max(role, 0.9)
    elif any(w in title_n for w in ("full stack", "fullstack", "software engineer", "software developer")):
        role = max(role, 0.75)
    return round(100 * (0.7 * role + 0.3), 1), "", []
