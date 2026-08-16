from __future__ import annotations

from sqlalchemy.orm import Session as DB

from hunt.adapters import (
    GreenhouseAdapter,
    LeverAdapter,
    WorkdayAdapter,
    canonical_key,
    content_hash,
    fingerprint_career,
    infer_geo_policy,
    search_broker,
)
from hunt.job_intel import extract_requirements, has_requirements
from hunt.models import Company, JobListing, JobSnapshot, JobSource, utcnow


def upsert_job(db: DB, company: Company | None, source: JobSource | None, item: dict) -> JobListing:
    company_name = (item.get("company_name") or (company.name if company else "Unknown"))[:200]
    title = (item["title"] or "Role")[:300]
    location = (item.get("location") or "")[:200]
    url = (item.get("apply_url") or "")[:800]
    desc = item.get("description") or item.get("snippet") or ""
    key = canonical_key(company_name, title, location, url)
    ch = content_hash(title, desc)
    lane = item.get("lane")
    policy = item.get("applicant_geo_policy")
    if not lane or not policy:
        lane, policy, countries = infer_geo_policy(location, desc)
        item.setdefault("eligible_countries", countries)
    region = item.get("region") or ""
    if not region:
        loc = location.lower()
        if any(
            x in loc
            for x in (
                "india",
                "bengaluru",
                "bangalore",
                "hyderabad",
                "pune",
                "chennai",
                "mumbai",
                "jaipur",
                "delhi",
                "noida",
                "gurgaon",
                "gurugram",
            )
        ):
            region = "IN"
        elif any(x in loc for x in ("united states", "usa", "new york", "seattle", "austin")):
            region = "US"
    existing = _existing_job(db, key, url, title, item)
    should_extract = item.get("completeness") in {"full", "pasted"} and bool(desc)
    if existing:
        if existing.content_hash != ch:
            db.add(
                JobSnapshot(
                    job_id=existing.id,
                    content_hash=ch,
                    title=title,
                    description=desc[:20000],
                )
            )
            existing.description = desc
            existing.title = title
            existing.content_hash = ch
            existing.verification = "changed"
        if url and url not in (existing.extra_apply_urls or []) and url != existing.apply_url:
            urls = list(existing.extra_apply_urls or [])
            urls.append(url)
            existing.extra_apply_urls = urls
        existing.is_active = True
        existing.updated_at = utcnow()
        if item.get("raw"):
            prev = existing.raw or {}
            incoming = item["raw"] or {}
            merged_info = {**(prev.get("company_info") or {}), **(incoming.get("company_info") or {})}
            existing.raw = {**prev, **incoming, "company_info": merged_info}
        if item.get("completeness"):
            existing.completeness = item["completeness"]
        if item.get("company_name") and item["company_name"].lower() not in {"unknown", "unknown company"}:
            existing.company_name = item["company_name"][:200]
        if item.get("location"):
            existing.location = item["location"][:200]
        if desc and (not existing.description or len(desc) > len(existing.description or "")):
            existing.description = desc
        if should_extract and not has_requirements(existing.requirements):
            existing.requirements = extract_requirements(title, existing.description or desc)
        if company is None and existing.company_name:
            company = _ensure_company(db, existing.company_name, item)
        if company and existing.company_id is None:
            existing.company_id = company.id
        return existing
    reqs = extract_requirements(title, desc) if should_extract else {}
    if company is None:
        company = _ensure_company(db, company_name, item)
    job = JobListing(
        company_id=company.id if company else None,
        source_id=source.id if source else None,
        canonical_key=key,
        title=title,
        company_name=company_name,
        location=location,
        description=desc,
        apply_url=url,
        career_url=(company.career_url if company else "") or item.get("career_url") or "",
        lane=lane,
        region=region,
        applicant_geo_policy=policy,
        eligible_countries=item.get("eligible_countries") or [],
        completeness=item.get("completeness") or "full",
        verification="unverified",
        content_hash=ch,
        requirements=reqs,
        raw=item.get("raw") or {},
        posted_at=utcnow(),
    )
    db.add(job)
    db.flush()
    db.add(JobSnapshot(job_id=job.id, content_hash=ch, title=title, description=desc[:20000]))
    return job


def _url_stem(url: str) -> str:
    return (url or "").split("?")[0].split("#")[0].rstrip("/").lower()


def _existing_job(db: DB, key: str, url: str, title: str, item: dict) -> JobListing | None:
    existing = db.query(JobListing).filter(JobListing.canonical_key == key).one_or_none()
    if existing:
        return existing
    stem = _url_stem(url)
    if not stem or (item.get("raw") or {}).get("source") != "pasted_url":
        return None
    row = (
        db.query(JobListing)
        .filter(JobListing.apply_url.ilike(stem + "%"))
        .order_by(JobListing.updated_at.desc())
        .first()
    )
    if row:
        return row
    return (
        db.query(JobListing)
        .filter(JobListing.career_url.ilike(stem + "%"))
        .order_by(JobListing.updated_at.desc())
        .first()
    )


def _ensure_company(db: DB, name: str, item: dict) -> Company | None:
    clean = (name or "").strip()
    if not clean or clean.lower() in {"unknown", "unknown company", "linkedin", "naukri"}:
        return None
    row = db.query(Company).filter(Company.name.ilike(clean)).one_or_none()
    if row:
        return row
    info = ((item.get("raw") or {}).get("company_info") or {}) if isinstance(item.get("raw"), dict) else {}
    homepage = ""
    if isinstance(info, dict):
        homepage = (info.get("url") or "")[:500]
    row = Company(name=clean[:200], homepage=homepage)
    db.add(row)
    db.flush()
    return row


def bulk_upsert_links(db: DB, items: list[dict]) -> list[JobListing]:
    """Insert many search/portal cards in one round-trip. No per-row flush."""
    prepared: list[tuple] = []
    for item in items:
        company_name = (item.get("company_name") or "Unknown")[:200]
        title = (item.get("title") or "Role")[:300]
        location = (item.get("location") or "")[:200]
        url = (item.get("apply_url") or "")[:800]
        desc = item.get("description") or item.get("snippet") or ""
        key = canonical_key(company_name, title, location, url)
        prepared.append((key, item, company_name, title, location, url, desc))
    keys = [p[0] for p in prepared]
    existing = {
        row.canonical_key: row
        for row in db.query(JobListing).filter(JobListing.canonical_key.in_(keys)).all()
    } if keys else {}
    out: list[JobListing] = []
    for key, item, company_name, title, location, url, desc in prepared:
        row = existing.get(key)
        if row:
            row.is_active = True
            row.updated_at = utcnow()
            out.append(row)
            continue
        lane, policy, countries = infer_geo_policy(location, desc)
        region = item.get("region") or ""
        if not region and "india" in location.lower():
            region = "IN"
        job = JobListing(
            canonical_key=key,
            title=title,
            company_name=company_name,
            location=location,
            description=desc,
            apply_url=url,
            career_url=item.get("career_url") or item.get("apply_url") or "",
            lane=item.get("lane") or lane,
            region=region,
            applicant_geo_policy=item.get("applicant_geo_policy") or policy,
            eligible_countries=item.get("eligible_countries") or countries,
            completeness=item.get("completeness") or "search_snippet",
            verification="unverified",
            content_hash=content_hash(title, desc),
            requirements={},
            raw=item.get("raw") or {},
            posted_at=utcnow(),
        )
        db.add(job)
        existing[key] = job
        out.append(job)
    if out:
        db.flush()
    return out


def poll_source(db: DB, source: JobSource) -> int:
    cfg = source.config or {}
    items: list[dict] = []
    if source.fetch_kind == "official_api" and cfg.get("provider") == "greenhouse":
        items = GreenhouseAdapter().list_jobs(cfg["board"])
        for it in items:
            it["company_name"] = cfg.get("company_name") or it["company_name"]
    elif source.fetch_kind == "official_api" and cfg.get("provider") == "lever":
        items = LeverAdapter().list_jobs(cfg["company"])
    elif source.fetch_kind == "career_ats" and cfg.get("provider") == "workday":
        items = WorkdayAdapter().list_jobs(cfg["host"], cfg["company"])
    elif source.fetch_kind == "search_index":
        q = cfg.get("query") or "software engineer"
        site = cfg.get("site")
        hits = search_broker(q, site=site)
        for h in hits:
            items.append(
                {
                    "title": h.get("title") or q,
                    "company_name": cfg.get("company_name") or (site or "Board"),
                    "location": cfg.get("location") or "",
                    "description": h.get("snippet") or "",
                    "apply_url": h.get("url") or "",
                    "completeness": "search_snippet",
                    "raw": h,
                }
            )
    count = 0
    company = None
    if cfg.get("company_id"):
        company = db.get(Company, cfg["company_id"])
    elif cfg.get("company_name"):
        company = db.query(Company).filter(Company.name.ilike(cfg["company_name"])).one_or_none()
    for item in items:
        upsert_job(db, company, source, item)
        count += 1
    source.last_polled_at = utcnow()
    return count


def resolve_company_career(db: DB, company: Company) -> Company:
    if not company.career_url:
        return company
    kind, meta = fingerprint_career(company.career_url)
    company.ats_kind = kind
    if meta.get("career_url"):
        company.career_url = meta["career_url"]
    return company


def poll_all(db: DB) -> dict:
    n = 0
    for source in db.query(JobSource).all():
        try:
            n += poll_source(db, source)
        except Exception:
            continue
    for company in db.query(Company).all():
        try:
            resolve_company_career(db, company)
        except Exception:
            continue
    return {"upserted": n}
