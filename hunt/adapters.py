from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from urllib.parse import quote_plus

import httpx
from selectolax.parser import HTMLParser

from hunt.config import get_settings
from hunt.portals import portal_keys_for_country, portal_urls


def canonical_key(company: str, title: str, location: str, url: str) -> str:
    raw = "|".join(
        [
            _norm(company),
            _norm(title),
            _norm(location),
            url.split("?")[0].rstrip("/").lower(),
        ]
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def content_hash(title: str, description: str) -> str:
    return hashlib.sha256(f"{title}\n{description}".encode()).hexdigest()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def role_key(title: str) -> str:
    t = _norm(title)
    t = re.sub(r"\b(sr|senior|jr|junior|i|ii|iii|1|2|3)\b", "", t)
    return re.sub(r"\s+", " ", t).strip() or _norm(title)


def company_key(name: str) -> str:
    return _norm(name)


GEO_OPEN = re.compile(
    r"remote worldwide|work from anywhere|visa sponsorship|open to (all|other) countr|relocation (provided|assistance)|applications from .+ countries",
    re.I,
)
GEO_LOCAL = re.compile(
    r"must be (authorized|authorised) to work|no sponsorship|citizens only|right to work in|india only|us (only|based)|uk only|gstin",
    re.I,
)


def infer_geo_policy(location: str, description: str) -> tuple[str, str, list[str]]:
    text = f"{location}\n{description}"
    loc = location.lower()
    if GEO_LOCAL.search(text) and not GEO_OPEN.search(text):
        region = "US" if any(x in loc for x in ("united states", "usa", "new york", "san francisco")) else ""
        if "india" in loc or "bengaluru" in loc or "bangalore" in loc or "hyderabad" in loc:
            region = "IN"
        if "london" in loc or "united kingdom" in loc or "uk" in loc:
            region = "GB"
        return "regional", "local_only", []
    if GEO_OPEN.search(text) or "worldwide" in loc or loc.strip() in {"remote", "anywhere"}:
        return "global", "open_international", []
    if any(x in loc for x in ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "noida")):
        return "regional", "local_only", ["IN"]
    if "remote" in loc:
        return "global", "unknown", []
    return "regional", "unknown", []


class GreenhouseAdapter:
    def list_jobs(self, board: str) -> list[dict[str, Any]]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            r = client.get(url)
            if r.status_code >= 400:
                return []
            data = r.json()
        out = []
        for job in data.get("jobs") or []:
            loc = (job.get("location") or {}).get("name") or ""
            desc = job.get("content") or ""
            company = board.replace("-", " ").title()
            title = job.get("title") or ""
            apply = job.get("absolute_url") or ""
            lane, policy, countries = infer_geo_policy(loc, desc)
            out.append(
                {
                    "external_id": str(job.get("id")),
                    "title": title,
                    "company_name": company,
                    "location": loc,
                    "description": _strip_html(desc),
                    "apply_url": apply,
                    "lane": lane,
                    "applicant_geo_policy": policy,
                    "eligible_countries": countries,
                    "completeness": "full",
                    "raw": job,
                }
            )
        return out


class LeverAdapter:
    def list_jobs(self, company: str) -> list[dict[str, Any]]:
        url = f"https://api.lever.co/v0/postings/{company}?mode=json"
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            r = client.get(url)
            if r.status_code >= 400:
                return []
            jobs = r.json()
        out = []
        for job in jobs or []:
            loc = job.get("categories", {}).get("location") or ""
            desc = job.get("descriptionPlain") or job.get("description") or ""
            title = job.get("text") or ""
            apply = job.get("hostedUrl") or job.get("applyUrl") or ""
            lane, policy, countries = infer_geo_policy(loc, desc)
            out.append(
                {
                    "external_id": job.get("id"),
                    "title": title,
                    "company_name": company.replace("-", " ").title(),
                    "location": loc,
                    "description": desc,
                    "apply_url": apply,
                    "lane": lane,
                    "applicant_geo_policy": policy,
                    "eligible_countries": countries,
                    "completeness": "full",
                    "raw": {"id": job.get("id")},
                }
            )
        return out


class WorkdayAdapter:
    def list_jobs(self, host: str, company: str) -> list[dict[str, Any]]:
        # Public Workday CXS search used by many career sites (e.g. Amex-style hosts).
        url = f"https://{host}/wday/cxs/{company}/jobs"
        payload = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}
        try:
            with httpx.Client(timeout=30, follow_redirects=True) as client:
                r = client.post(url, json=payload, headers={"Accept": "application/json"})
                if r.status_code >= 400:
                    return []
                data = r.json()
        except Exception:
            return []
        out = []
        for job in data.get("jobPostings") or []:
            loc = job.get("locationsText") or ""
            title = job.get("title") or ""
            path = job.get("externalPath") or ""
            apply = f"https://{host}{path}" if path else f"https://{host}"
            lane, policy, countries = infer_geo_policy(loc, title)
            out.append(
                {
                    "external_id": job.get("bulletFields", [""])[0] if job.get("bulletFields") else path,
                    "title": title,
                    "company_name": company,
                    "location": loc,
                    "description": job.get("jobPostingInfo", {}).get("jobDescription") or "",
                    "apply_url": apply,
                    "lane": lane,
                    "applicant_geo_policy": policy,
                    "eligible_countries": countries,
                    "completeness": "full",
                    "raw": job,
                }
            )
        return out


def fingerprint_career(url: str) -> tuple[str, dict[str, str]]:
    try:
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            r = client.get(url)
            final = str(r.url)
            html = r.text[:80000]
    except Exception:
        return "unknown", {"career_url": url}
    blob = (final + " " + html).lower()
    if "greenhouse.io" in blob or "boards.greenhouse.io" in blob:
        return "greenhouse", {"career_url": final}
    if "jobs.lever.co" in blob:
        return "lever", {"career_url": final}
    if "ashbyhq.com" in blob:
        return "ashby", {"career_url": final}
    if "myworkdayjobs.com" in blob or "workday" in blob:
        return "workday", {"career_url": final}
    if "smartrecruiters.com" in blob:
        return "smartrecruiters", {"career_url": final}
    if "icims.com" in blob:
        return "icims", {"career_url": final}
    return "html", {"career_url": final}


_search_index_dead = False


def search_index_available() -> bool:
    return not _search_index_dead


def search_broker(query: str, site: str | None = None, count: int = 8) -> list[dict[str, Any]]:
    q = f"site:{site} {query}" if site else query
    settings = get_settings()
    hits: list[dict[str, Any]] = []
    if not _search_index_dead:
        if settings.bing_search_key:
            hits = _bing(q, count)
        elif settings.google_cse_key and settings.google_cse_id:
            hits = _google_cse(q, count)
    if hits:
        return hits
    return _fallback_search_links(query, site)


def _bing(q: str, count: int) -> list[dict[str, Any]]:
    headers = {"Ocp-Apim-Subscription-Key": get_settings().bing_search_key}
    with httpx.Client(timeout=20) as client:
        r = client.get(
            "https://api.bing.microsoft.com/v7.0/search",
            params={"q": q, "count": count},
            headers=headers,
        )
        if r.status_code >= 400:
            return []
        pages = r.json().get("webPages", {}).get("value") or []
    return [
        {
            "title": p.get("name"),
            "url": p.get("url"),
            "snippet": p.get("snippet"),
            "completeness": "search_snippet",
        }
        for p in pages
    ]


def _google_cse(q: str, count: int) -> list[dict[str, Any]]:
    global _search_index_dead
    s = get_settings()
    with httpx.Client(timeout=4) as client:
        r = client.get(
            "https://www.googleapis.com/customsearch/v1",
            params={"key": s.google_cse_key, "cx": s.google_cse_id, "q": q, "num": min(count, 10)},
        )
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400:
            err = (body.get("error") or {}).get("message") or r.text[:200]
            print(f"[hunt search] Google CSE {r.status_code}: {err}")
            if r.status_code in {403, 429}:
                _search_index_dead = True
            return []
        items = body.get("items") or []
    return [
        {
            "title": i.get("title"),
            "url": i.get("link"),
            "snippet": i.get("snippet"),
            "completeness": "search_snippet",
        }
        for i in items
    ]


def board_urls(query: str) -> dict[str, str]:
    q = quote_plus(query)
    slug = "-".join(query.split())
    return {
        "naukri.com": f"https://www.naukri.com/{slug}-jobs",
        "linkedin.com": f"https://www.linkedin.com/jobs/search/?keywords={q}",
        "indeed.co.in": f"https://in.indeed.com/jobs?q={q}",
        "indeed.com": f"https://www.indeed.com/jobs?q={q}",
        "glassdoor.co.in": f"https://www.glassdoor.co.in/Job/jobs.htm?sc.keyword={q}",
        "glassdoor.com": f"https://www.glassdoor.com/Job/jobs.htm?sc.keyword={q}",
        "ambitionbox.com": f"https://www.ambitionbox.com/jobs/search?q={q}",
        "instahyre.com": f"https://www.instahyre.com/search-jobs/?q={q}",
        "foundit.in": f"https://www.foundit.in/srp/results?query={q}",
        "shine.com": f"https://www.shine.com/job-search/{slug}-jobs",
        "internshala.com": f"https://internshala.com/internships/keywords-{slug}",
        "wellfound.com": f"https://wellfound.com/jobs?q={q}",
        "hirist.tech": f"https://www.hirist.tech/search/{q}",
        "cutshort.io": f"https://cutshort.io/jobs?q={q}",
        "timesjobs.com": f"https://www.timesjobs.com/candidate/job-search.html?searchType=personalizedSearch&txtKeywords={q}",
        "iimjobs.com": f"https://www.iimjobs.com/search/{slug}-jobs",
        "levels.fyi": f"https://www.levels.fyi/jobs?search={q}",
        "weworkremotely.com": f"https://weworkremotely.com/remote-jobs/search?term={q}",
        "remoteok.com": f"https://remoteok.com/remote-{slug}-jobs",
        "otta.com": f"https://app.otta.com/jobs?search={q}",
        **portal_urls(query),
    }


IN_BOARDS = (
    "naukri.com",
    "linkedin.com",
    "indeed.co.in",
    "glassdoor.co.in",
    "ambitionbox.com",
    "instahyre.com",
    "foundit.in",
    "shine.com",
    "internshala.com",
    "wellfound.com",
    "hirist.tech",
    "cutshort.io",
    "timesjobs.com",
)

GLOBAL_BOARDS = (
    "linkedin.com",
    "indeed.com",
    "glassdoor.com",
    "wellfound.com",
    "levels.fyi",
    "weworkremotely.com",
    "remoteok.com",
    "otta.com",
)


def boards_for_country(country: str) -> tuple[str, ...]:
    if (country or "IN").upper() == "IN":
        boards = IN_BOARDS + tuple(b for b in GLOBAL_BOARDS if b not in IN_BOARDS)
    else:
        boards = GLOBAL_BOARDS
    return boards + portal_keys_for_country(country)


def _fallback_search_links(query: str, site: str | None) -> list[dict[str, Any]]:
    """When search APIs are down or over quota, emit Open-on-{board} deep links."""
    catalogs = board_urls(query)
    if site:
        host = site.replace("www.", "")
        url = catalogs.get(host) or f"https://www.google.com/search?q={quote_plus('site:' + site + ' ' + query)}"
        return [_board_hit(host, url, query)]
    return [_board_hit(host, url, query) for host, url in catalogs.items()]


def _board_hit(host: str, url: str, query: str) -> dict[str, Any]:
    return {
        "title": f"Search {host} for {query}",
        "url": url,
        "snippet": f"Open {host} in your account for {query}.",
        "completeness": "search_snippet",
        "locked": True,
    }


def _strip_html(html: str) -> str:
    if not html:
        return ""
    try:
        return HTMLParser(html).text(separator=" ", strip=True)
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)
