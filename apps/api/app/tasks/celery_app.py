from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("pulseai", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.beat_schedule = {
    "check-anomalies-every-five-minutes": {
        "task": "app.tasks.alerts.check_anomalies",
        "schedule": 300.0,
    }
}
celery_app.conf.timezone = "UTC"
