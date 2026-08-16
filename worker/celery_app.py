from celery import Celery
from celery.schedules import crontab

from hunt.config import get_settings

settings = get_settings()
celery = Celery("hunt", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.timezone = "UTC"
celery.conf.beat_schedule = {
    "poll-sources": {"task": "worker.tasks.poll_sources", "schedule": 30 * 60},
    "refresh-intel": {
        "task": "worker.tasks.refresh_stale_intel",
        "schedule": crontab(hour=3, minute=15),
    },
}
