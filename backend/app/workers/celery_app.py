from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "wildecho",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour
    task_soft_time_limit=3000,  # 50 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=10,
    result_expires=86400,  # 24 hours
)

# Task routing
celery_app.conf.task_routes = {
    "app.workers.tasks.process_recording_task": {"queue": "audio_processing"},
    "app.workers.tasks.train_model_task": {"queue": "model_training"},
}

# Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    "check-stale-microphones": {
        "task": "app.workers.tasks.check_stale_microphones",
        "schedule": 30.0,  # Every 30 seconds
    },
    "cleanup-old-jobs": {
        "task": "app.workers.tasks.cleanup_old_jobs",
        "schedule": 3600.0,  # Every hour
    },
}