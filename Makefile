infra:
	docker compose up -d
api:
	cd apps/backend && uv run uvicorn app.main:app --reload --port 8000
worker:
	cd apps/backend && uv run celery -A app.worker.celery_app:celery_app worker --loglevel=info --pool=solo
test:
	cd ai-engine && uv run pytest -q