from datetime import datetime, timedelta
from email.message import EmailMessage
import smtplib

import httpx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Trace
from app.tasks.celery_app import celery_app


async def send_slack(message: str) -> None:
    settings = get_settings()
    if settings.slack_webhook_url:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(settings.slack_webhook_url, json={"text": message})


def send_email(message: str) -> None:
    settings = get_settings()
    if not (
        settings.smtp_host
        and settings.smtp_user
        and settings.smtp_password
        and settings.alert_email_to
    ):
        return
    email = EmailMessage()
    email["Subject"] = "PulseAI anomaly alert"
    email["From"] = settings.smtp_user
    email["To"] = settings.alert_email_to
    email.set_content(message)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(email)


@celery_app.task(name="app.tasks.alerts.check_anomalies")
def check_anomalies() -> dict:
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        recent_since = now - timedelta(minutes=15)
        baseline_since = now - timedelta(hours=24)
        recent = (
            db.scalar(select(func.avg(Trace.latency_ms)).where(Trace.started_at >= recent_since))
            or 0
        )
        baseline = (
            db.scalar(
                select(func.avg(Trace.latency_ms)).where(
                    Trace.started_at >= baseline_since,
                    Trace.started_at < recent_since,
                )
            )
            or 0
        )
        spike = bool(baseline and recent > baseline * 2.5 and recent > 2000)
        message = (
            f"PulseAI latency anomaly: recent avg {recent:.0f}ms vs 24h baseline {baseline:.0f}ms"
        )
        if spike:
            import asyncio

            asyncio.run(send_slack(message))
            send_email(message)
        return {"spike": spike, "recent_latency_ms": recent, "baseline_latency_ms": baseline}
    finally:
        db.close()
