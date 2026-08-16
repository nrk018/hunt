from __future__ import annotations

from hunt.config import get_settings
from hunt.models import Company, CreditPack, JobListing, JobSource, Plan


def seed(db) -> None:
    if db.get(Plan, "free") is None:
        db.add(Plan(code="free", name="Free", monthly_allowance=10, alerts=False, watchlist_limit=5, price_paise=0))
        db.add(
            Plan(
                code="pro",
                name="Pro",
                monthly_allowance=100,
                alerts=True,
                watchlist_limit=50,
                price_paise=49900,
            )
        )
        db.add(CreditPack(code="pack20", searches=20, price_paise=9900))
        db.add(CreditPack(code="pack50", searches=50, price_paise=19900))
        db.add(CreditPack(code="pack100", searches=100, price_paise=34900))
        db.flush()

    companies = [
        {
            "name": "Infosys",
            "aliases": ["Infosys Limited", "Infosys Ltd"],
            "homepage": "https://www.infosys.com",
            "career_url": "https://www.infosys.com/careers/",
            "default_region": "IN",
        },
        {
            "name": "American Express",
            "aliases": ["Amex", "American Express India"],
            "homepage": "https://www.americanexpress.com",
            "career_url": "https://aexp.eightfold.ai/careers",
            "default_region": "US",
            "workday_host": "",
        },
        {
            "name": "Tata Consultancy Services",
            "aliases": ["TCS"],
            "homepage": "https://www.tcs.com",
            "career_url": "https://www.tcs.com/careers",
            "default_region": "IN",
        },
        {
            "name": "Accenture",
            "aliases": [],
            "homepage": "https://www.accenture.com",
            "career_url": "https://www.accenture.com/in-en/careers",
            "default_region": "IN",
            "greenhouse_slug": "",
        },
        {
            "name": "Stripe",
            "aliases": [],
            "homepage": "https://stripe.com",
            "career_url": "https://stripe.com/jobs",
            "default_region": "US",
            "greenhouse_slug": "stripe",
        },
    ]
    by_name: dict[str, Company] = {}
    for c in companies:
        row = db.query(Company).filter(Company.name == c["name"]).one_or_none()
        if row is None:
            row = Company(
                name=c["name"],
                aliases=c.get("aliases") or [],
                homepage=c.get("homepage") or "",
                career_url=c.get("career_url") or "",
                default_region=c.get("default_region") or "IN",
                greenhouse_slug=c.get("greenhouse_slug") or "",
                workday_host=c.get("workday_host") or "",
            )
            db.add(row)
            db.flush()
        by_name[row.name] = row

    if db.query(JobSource).count() == 0:
        db.add(
            JobSource(
                name="Stripe Greenhouse",
                lane="global",
                region="",
                fetch_kind="official_api",
                config={"provider": "greenhouse", "board": "stripe", "company_name": "Stripe"},
            )
        )
        db.add(
            JobSource(
                name="Naukri Infosys search",
                lane="regional",
                region="IN",
                fetch_kind="search_index",
                config={
                    "site": "naukri.com",
                    "query": "Infosys System Engineer Bangalore",
                    "company_name": "Infosys",
                    "location": "Bengaluru, India",
                },
            )
        )
        db.add(
            JobSource(
                name="LinkedIn global SWE",
                lane="global",
                region="",
                fetch_kind="search_index",
                config={
                    "site": "linkedin.com",
                    "query": "Software Engineer remote worldwide",
                    "company_name": "Various",
                },
            )
        )
        db.flush()

    if db.query(JobListing).count() == 0:
        samples = [
            dict(
                company="Infosys",
                title="System Engineer",
                location="Bengaluru, India",
                lane="regional",
                region="IN",
                policy="local_only",
                completeness="full",
                apply="https://www.infosys.com/careers/",
                desc=(
                    "Infosys System Engineer for Bengaluru. Java, SQL, and communication skills. "
                    "Must have authorization to work in India. No visa sponsorship."
                ),
            ),
            dict(
                company="Infosys",
                title="Java Developer",
                location="Pune, India",
                lane="regional",
                region="IN",
                policy="local_only",
                completeness="full",
                apply="https://www.infosys.com/careers/",
                desc="Java, Spring Boot, microservices. 2+ years. India only.",
            ),
            dict(
                company="American Express",
                title="Software Engineer",
                location="Bengaluru, India",
                lane="regional",
                region="IN",
                policy="local_only",
                completeness="full",
                apply="https://aexp.eightfold.ai/careers",
                desc="Python, Java, distributed systems. Amex Bengaluru technology center.",
            ),
            dict(
                company="American Express",
                title="Software Engineer",
                location="London, UK",
                lane="regional",
                region="GB",
                policy="local_only",
                completeness="full",
                apply="https://aexp.eightfold.ai/careers",
                desc="Must have the right to work in the UK. No sponsorship.",
            ),
            dict(
                company="Stripe",
                title="Software Engineer, Backend",
                location="Remote",
                lane="global",
                region="",
                policy="open_international",
                completeness="full",
                apply="https://stripe.com/jobs",
                desc="Remote worldwide. Python, Ruby, distributed systems. Visa sponsorship considered.",
            ),
        ]
        from hunt.ingest import upsert_job

        for s in samples:
            upsert_job(
                db,
                by_name.get(s["company"]),
                None,
                {
                    "title": s["title"],
                    "company_name": s["company"],
                    "location": s["location"],
                    "description": s["desc"],
                    "apply_url": s["apply"],
                    "lane": s["lane"],
                    "region": s["region"],
                    "applicant_geo_policy": s["policy"],
                    "completeness": s["completeness"],
                    "career_url": by_name[s["company"]].career_url if s["company"] in by_name else "",
                },
            )


def maybe_log_email(kind: str, to: str, link: str) -> None:
    settings = get_settings()
    print(f"[hunt email:{kind}] to={to} link={link}")
    if not settings.resend_api_key:
        return
    try:
        import httpx

        httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={
                "from": settings.resend_from,
                "to": [to],
                "subject": "Hunt",
                "text": link,
            },
            timeout=15,
        )
    except Exception:
        pass
