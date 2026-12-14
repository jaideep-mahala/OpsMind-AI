infra:
	docker compose up -d
api:
	cd apps/backend && uv run uvicorn app.main:app --reload --port 8000
worker:
	cd apps/backend && uv run celery -A app.worker.celery_app:celery_app worker -Q celery -n ingest@%h --loglevel=info --pool=solo
worker-agent:
	cd apps/backend && uv run celery -A app.worker.celery_app:celery_app worker -Q investigations -n agent@%h --loglevel=info --pool=solo
test:
	cd ai-engine && uv run pytest -q
eval-retrieval:
	cd apps/backend && PYTHONPATH=. uv run python ../../scripts/run_eval.py --orgs eval-auto --sweep
eval-generation:
	cd apps/backend && PYTHONPATH=. uv run python ../../scripts/run_generation_eval.py --limit 6
