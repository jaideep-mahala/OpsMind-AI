# app/worker/celery_app.py
from celery import Celery

from app.core.config import settings

celery_app = Celery("opsmind", broker=settings.celery_broker_url, include=["app.worker.tasks"])
celery_app.conf.update(
    task_acks_late=True,              # a job is only acknowledged after it finishes
    worker_prefetch_multiplier=1,     # long jobs: don't hoard tasks
    task_ignore_result=True,          # status lives in Postgres, not the Celery result backend
    broker_connection_retry_on_startup=True,
    task_routes={"run_investigation": {"queue": "investigations"}},
)