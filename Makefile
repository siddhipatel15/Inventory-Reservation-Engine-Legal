.PHONY: up down logs migrate seed test test-concurrency lint format frontend-dev frontend-build reconcile

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api-1 api-2 celery-worker outbox-worker

migrate:
	docker compose run --rm migrate

seed:
	docker compose exec api-1 python scripts/seed_data.py

reconcile:
	docker compose exec api-1 python scripts/reconcile_inventory.py

test:
	pytest -v

test-concurrency:
	pytest -v tests/integration/test_concurrency.py tests/concurrency/

lint:
	ruff check app tests scripts

format:
	ruff format --check app tests scripts

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build
