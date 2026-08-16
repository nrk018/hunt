"""Score a job the user already found. Public pages only — no login bypass."""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel
from selectolax.parser import HTMLParser
from sqlalchemy.orm import Session as DB

from hunt.adapters import infer_geo_policy
from hunt.ingest import upsert_job
from hunt.llm import extract_model
from hunt.matching import eligible_for_user, score_match
from hunt.models import CandidateProfile, JobListing, Match, User

LOGIN_MARKERS = (
    "sign in",
    "log in",
    "join linkedin",
    "authwall",
    "captcha",
    "verify you are human",
    "please log in",
    "create an account to continue",
    "login to continue",
    "register to apply",
    "linkedin login",
)

LOGIN_TITLES = (
    "sign in",
    "log in",
    "login",
    "join linkedin",
    "linkedin login",
    "sign in | linkedin",
    "linkedin — linkedin login",
)

# These boards do not expose a public job body to Hunt. User must paste the text.
WALLED_HOSTS = (
    "linkedin.com",
    "www.linkedin.com",
    "naukri.com",
    "www.naukri.com",
    "glassdoor.com",
    "www.glassdoor.com",
    "glassdoor.co.in",
    "www.glassdoor.co.in",
    "indeed.com",
    "www.indeed.com",
    "in.indeed.com",
)

UA = "HuntJobReader/1.0 (+https://localhost; public job pages only)"

_GH = re.compile(r"greenhouse\.io/(?:embed/)?([^/]+)/jobs/(\d+)", re.I)
_GH_JID = re.compile(r"[?&]gh_jid=(\d+)", re.I)
_LEVER = re.compile(r"jobs\.lever\.co/([^/]+)/([a-z0-9-]+)", re.I)
_ASHBY = re.compile(r"(?:jobs\.)?ashbyhq\.com/(?:[^/]+/)?([^/]+)/([a-z0-9-]+)", re.I)


class PastedFields(BaseModel):
    title: str = ""
    company_name: str = ""
    location: str = ""
    description: str = ""


class PasteError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def score_pasted_url(
    db: DB,
    user: User,
    profile: CandidateProfile,
    url: str,
    text: str = "",
    title: str = "",
    company_name: str = "",
    location: str = "",
    company_info: dict | None = None,
) -> Match:
    url = _clean_url(url)
    item = _from_ats(url)
    locked = False
    if item is None:
        try:
            item = _from_public_page(url)
        except PasteError as exc:
            if exc.code == "login_wall" and text.strip():
                locked = True
                item = None
            else:
                raise
    if item is None and (text.strip() or title.strip()):
        item = _from_user_text(url, text, title=title, company_name=company_name, location=location)
        if locked:
            item["raw"]["login_wall"] = True
    if item is None:
        raise PasteError(
            "login_wall",
            "This page is behind a login. Open it in your browser, then paste the title and description here.",
        )
    if _is_login_title(item.get("title") or "") or _is_login_title(item.get("company_name") or ""):
        raise PasteError(
            "login_wall",
            "That URL opened a login page, not a job. Copy the role title and description from your browser and paste them below.",
        )
    if title.strip():
        item["title"] = title.strip()[:300]
    if company_name.strip() and not _is_login_title(company_name):
        item["company_name"] = company_name.strip()[:200]
    loc = _clean_location(location or item.get("location") or "")
    if loc:
        item["location"] = loc
    info = _clean_company_info(company_info)
    current_co = (item.get("company_name") or "").strip().lower()
    if info.get("name") and current_co in {"", "unknown", "unknown company"}:
        item["company_name"] = info["name"][:200]
    if not (item.get("title") or "").strip():
        raise PasteError("empty", "Could not read a job title from that page.")
    prev_raw = item.get("raw") or {}
    prev_info = prev_raw.get("company_info") if isinstance(prev_raw.get("company_info"), dict) else {}
    item["raw"] = {
        **prev_raw,
        "source": "pasted_url",
        "pasted_url": url,
        "company_info": {**prev_info, **info},
    }
    item["completeness"] = "pasted"
    job = upsert_job(db, None, None, item)
    data = profile.data or {}
    ok, reason = eligible_for_user(job, user)
    score, explanation, missing = score_match(data, job, job.requirements, allow_llm=True)
    if not explanation:
        explanation = f"Scored from the posting you pasted: {job.company_name} — {job.title}."
    match = (
        db.query(Match)
        .filter(Match.user_id == user.id, Match.job_id == job.id, Match.profile_id == profile.id)
        .one_or_none()
    )
    if match is None:
        match = Match(user_id=user.id, job_id=job.id, profile_id=profile.id)
        db.add(match)
    match.score = score
    match.eligible = ok
    match.ineligible_reason = reason
    match.explanation = explanation
    match.missing_skills = missing
    db.flush()
    return match


def is_pasted(job: JobListing | None) -> bool:
    if job is None:
        return False
    return (job.raw or {}).get("source") == "pasted_url" or job.completeness == "pasted"


def _clean_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise PasteError("bad_url", "Paste a job URL first.")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PasteError("bad_url", "Only http(s) job URLs are allowed.")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
        raise PasteError("bad_url", "That host is not a public job page.")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as exc:
        raise PasteError("bad_url", "Could not resolve that host.") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.version == 6 and getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise PasteError("bad_url", "That host is not a public job page.")
    return url


def _from_ats(url: str) -> dict[str, Any] | None:
    gh = _GH.search(url)
    jid = _GH_JID.search(url)
    if gh or (jid and "greenhouse" in url.lower()):
        board = gh.group(1) if gh else ""
        job_id = gh.group(2) if gh else jid.group(1)
        if not board:
            return None
        api = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
        data = _get_json(api)
        if not data:
            return None
        loc = ((data.get("location") or {}).get("name")) or ""
        title = data.get("title") or ""
        desc = _text_from_html(data.get("content") or "")
        apply = data.get("absolute_url") or url
        return _item(title, board.replace("-", " ").title(), loc, desc, apply, {"ats": "greenhouse"})
    lever = _LEVER.search(url)
    if lever:
        company, job_id = lever.group(1), lever.group(2)
        data = _get_json(f"https://api.lever.co/v0/postings/{company}/{job_id}")
        if not data:
            return None
        loc = (data.get("categories") or {}).get("location") or ""
        title = data.get("text") or ""
        desc = data.get("descriptionPlain") or _text_from_html(data.get("description") or "")
        apply = data.get("hostedUrl") or data.get("applyUrl") or url
        return _item(title, company.replace("-", " ").title(), loc, desc, apply, {"ats": "lever"})
    ashby = _ASHBY.search(url)
    if ashby:
        # Public Ashby posting pages often include JSON-LD; fall through to HTML if API 404s.
        return None
    return None


def _walled_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in WALLED_HOSTS or any(host.endswith("." + h) for h in WALLED_HOSTS if not h.startswith("www."))


def _is_login_title(title: str) -> bool:
    t = re.sub(r"\s+", " ", (title or "").lower()).strip()
    if not t:
        return False
    if any(t == m or t.startswith(m) or m in t for m in LOGIN_TITLES):
        return True
    return "sign in" in t or t.endswith(" login")


def _from_public_page(url: str) -> dict[str, Any]:
    if _walled_host(url):
        raise PasteError(
            "login_wall",
            "LinkedIn, Naukri, Indeed, and Glassdoor do not give Hunt the job text. "
            "Open the role in your browser, copy the title and description, and paste them below.",
        )
    try:
        with httpx.Client(timeout=8, follow_redirects=True, headers={"User-Agent": UA}) as client:
            r = client.get(url)
    except httpx.HTTPError as exc:
        raise PasteError("fetch_failed", "Could not open that URL.") from exc
    if r.status_code in {401, 403}:
        raise PasteError("login_wall", "This page blocked the request. Paste the job text instead.")
    if r.status_code >= 400:
        raise PasteError("fetch_failed", f"That page returned HTTP {r.status_code}.")
    html = r.text[:1_200_000]
    low = html.lower()
    if "jobposting" not in low and any(m in low for m in LOGIN_MARKERS):
        raise PasteError("login_wall", "This page looks like a login wall. Paste the job text instead.")
    fields = _json_ld_job(html) or _meta_job(html, url)
    if not fields.title or _is_login_title(fields.title):
        raise PasteError("empty", "No public job posting found on that page.")
    return _item(fields.title, fields.company_name, fields.location, fields.description, url, {"ats": "html"})


def _from_user_text(
    url: str,
    text: str,
    title: str = "",
    company_name: str = "",
    location: str = "",
) -> dict[str, Any]:
    parsed = None
    if not (title and company_name):
        parsed = extract_model(
            "Extract the job title, company, location, and a short description from the user's pasted posting. "
            "Do not invent employers. If a field is missing, leave it empty. "
            "Company is the employer, never LinkedIn or Naukri.",
            f"URL: {url}\n\n{text}",
            PastedFields,
        )
    junk = {"linkedin.com", "linkedin", "naukri.com", "naukri", "indeed.com", "unknown", "unknown company"}
    title = title or (parsed.title if parsed else "") or _first_line(text)
    company = company_name or (parsed.company_name if parsed else "")
    if company.lower().strip() in junk:
        company = ""
    if not company:
        company = "Unknown company"
    loc = _clean_location(location or (parsed.location if parsed else ""))
    desc = (parsed.description if parsed else "") or text[:8000]
    return _item(title, company, loc, desc, url, {"ats": "user_text"})


def _json_ld_job(html: str) -> PastedFields | None:
    tree = HTMLParser(html)
    for node in tree.css('script[type="application/ld+json"]'):
        raw = node.text() or ""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        blocks = data if isinstance(data, list) else [data]
        for block in blocks:
            if not isinstance(block, dict):
                continue
            types = block.get("@type")
            types = [types] if isinstance(types, str) else (types or [])
            if "JobPosting" not in types:
                continue
            org = block.get("hiringOrganization") or {}
            if isinstance(org, list):
                org = org[0] if org else {}
            loc = block.get("jobLocation") or {}
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            addr = loc.get("address") if isinstance(loc, dict) else {}
            if isinstance(addr, dict):
                place = ", ".join(
                    x for x in (addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")) if x
                )
            else:
                place = str(loc) if loc else ""
            desc = _text_from_html(str(block.get("description") or ""))
            return PastedFields(
                title=str(block.get("title") or ""),
                company_name=str((org or {}).get("name") or ""),
                location=place,
                description=desc,
            )
    return None


def _meta_job(html: str, url: str) -> PastedFields:
    tree = HTMLParser(html)
    title = _meta(tree, "og:title") or (tree.css_first("h1").text() if tree.css_first("h1") else "") or (
        tree.css_first("title").text() if tree.css_first("title") else ""
    )
    title = re.sub(r"\s+\|\s+LinkedIn.*$", "", title or "", flags=re.I).strip()
    desc = _meta(tree, "og:description") or _meta(tree, "description")
    main = tree.css_first("main") or tree.css_first("article")
    body = (main.text(separator="\n", strip=True) if main else "")[:6000]
    company = _meta(tree, "og:site_name") or (urlparse(url).hostname or "").replace("www.", "")
    if " at " in title.lower():
        left, _, right = title.partition(" at ")
        if left and right:
            title, company = left.strip(), right.split("|")[0].strip()
    return PastedFields(title=title[:300], company_name=company[:200], location="", description=(desc or body)[:8000])


def _meta(tree: HTMLParser, name: str) -> str:
    node = tree.css_first(f'meta[property="{name}"]') or tree.css_first(f'meta[name="{name}"]')
    return (node.attributes.get("content") or "").strip() if node else ""


def _item(title: str, company: str, location: str, desc: str, apply: str, raw: dict) -> dict[str, Any]:
    lane, policy, countries = infer_geo_policy(location, desc)
    return {
        "title": (title or "Role")[:300],
        "company_name": (company or "Unknown")[:200],
        "location": (location or "")[:200],
        "description": (desc or "")[:20000],
        "apply_url": apply[:800],
        "career_url": apply[:800],
        "lane": lane,
        "applicant_geo_policy": policy,
        "eligible_countries": countries,
        "completeness": "full",
        "raw": raw,
    }


def _get_json(url: str) -> dict[str, Any] | None:
    try:
        with httpx.Client(timeout=8, follow_redirects=True, headers={"User-Agent": UA}) as client:
            r = client.get(url)
        if r.status_code >= 400:
            return None
        data = r.json()
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _text_from_html(html: str) -> str:
    if not html:
        return ""
    try:
        return HTMLParser(html).text(separator=" ", strip=True)
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)


def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()[:300]
    return "Pasted role"


def _clean_location(loc: str) -> str:
    parts = [p.strip() for p in re.split(r"\s*[·•|]\s+", loc or "") if p.strip()]
    if not parts:
        return ""
    skip = re.compile(
        r"applicant|ago|promoted|reposted|connections?|easy apply|be an early|see more|alumni|clicked|viewed",
        re.I,
    )
    place: list[str] = []
    workplace = ""
    for part in parts:
        if skip.search(part):
            continue
        if re.match(r"^(on-?site|hybrid|remote)$", part, re.I):
            workplace = part
            continue
        if len(part) < 90:
            place.append(part)
    out = place[0] if place else ""
    if workplace:
        out = f"{out} · {workplace}" if out else workplace
    return out[:200]


def _clean_company_info(raw: dict | None) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    limits = {
        "name": 200,
        "industry": 200,
        "size": 120,
        "headquarters": 200,
        "about": 2000,
        "url": 500,
        "followers": 80,
    }
    for key, limit in limits.items():
        value = raw.get(key)
        if isinstance(value, str) and value.strip() and not _is_login_title(value):
            out[key] = value.strip()[:limit]
    return out
