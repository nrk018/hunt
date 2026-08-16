from hunt.db import SessionLocal
from hunt.ingest import poll_all
from hunt.interview import get_or_research
from hunt.models import JobListing
from worker.celery_app import celery


@celery.task(name="worker.tasks.poll_sources")
def poll_sources() -> dict:
    db = SessionLocal()
    try:
        result = poll_all(db)
        db.commit()
        return result
    finally:
        db.close()


@celery.task(name="worker.tasks.refresh_stale_intel")
def refresh_stale_intel() -> int:
    db = SessionLocal()
    try:
        jobs = db.query(JobListing).filter(JobListing.is_active.is_(True)).limit(40).all()
        n = 0
        for job in jobs:
            get_or_research(db, job.company_name, job.title)
            n += 1
        db.commit()
        return n
    finally:
        db.close()
