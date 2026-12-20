from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "nuoiheomo",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    include=[
        "app.modules.buyer.integrations.outlook.tasks",
        "app.modules.buyer.alerts_service",
        "app.modules.buyer.tasks",
        "app.modules.opportunity.alerts_service",
    ],
    beat_schedule={
        "outlook-delta-sync-every-10m": {
            "task": "buyer.sync_all_active_outlook_mailboxes",
            "schedule": 600.0,
        },
        "buyer-alert-escalation-sweep-hourly": {
            "task": "buyer.run_alert_escalation_sweep",
            "schedule": 3600.0,
        },
        "opportunity-alert-escalation-sweep-hourly": {
            "task": "opportunity.run_alert_escalation_sweep",
            "schedule": 3600.0,
        },
        "buyer-async-jobs-cleanup-every-30m": {
            "task": "buyer.cleanup_expired_async_jobs",
            "schedule": 1800.0,
        },
    },
)


@celery_app.task(name="core.health_ping")
def health_ping() -> dict[str, str]:
    return {"status": "pong"}
