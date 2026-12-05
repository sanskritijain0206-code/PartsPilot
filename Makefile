.PHONY: evaluate check-gemini check-github n8n n8n-setup n8n-connect n8n-restart n8n-stop n8n-logs
.PHONY: help setup install install-backend install-frontend docker-build-runners migrate dev run-backend run-frontend build-frontend start test test-security test-e2e docker-clean-sandboxes clean

VENV    = backend/.venv
PY      = $(abspath $(VENV))/bin/python
PIP     = $(abspath $(VENV))/bin/pip

help:
	@echo "PartsPilot commands:"
	@echo "  make setup                  First-time setup: .env file, backend + frontend dependencies, database"
	@echo "  make docker-build-runners   Build the 3 sandbox Docker images (Docker Desktop must be running)"
	@echo "  make dev                    Run backend (:8000) and frontend (:5173) together for development"
	@echo "  make start                  Build the frontend and serve everything from http://localhost:8000"
	@echo "  make test                   Run the backend test suite"
	@echo "  make test-security          Run only the Docker sandbox security tests"
	@echo "  make test-e2e               Run the browser click-through test (server must be running on :8000)"
	@echo "  make evaluate               Run the agent on all labelled repos and score it (precision, recall, ...)"
	@echo "  make check-gemini           Check that your Gemini key and model work"
	@echo "  make check-github REPO=o/r  Check that your GitHub token can open issues (posts nothing)"
	@echo "  make n8n                    Start n8n (intake form + email notifications) at http://localhost:5678"
	@echo "  make n8n-setup              Import and publish the PartsPilot workflows into n8n"
	@echo "  make n8n-connect            Create the n8n API key, fill in .env and set up n8n (PartsPilot must be running)"
	@echo "  make n8n-stop / n8n-logs    Stop n8n / show its logs"
	@echo "  make migrate                Apply database migrations"
	@echo "  make docker-clean-sandboxes Remove leftover sandbox containers/volumes"
	@echo "  make clean                  Remove caches and build output"

setup:
	@test -f .env || (cp .env.example .env && echo "Created .env - add your SECRET_KEY and GEMINI_API_KEY")
	$(MAKE) install migrate

install: install-backend install-frontend

install-backend:
	cd backend && python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r backend/requirements.txt

install-frontend:
	cd frontend && npm install

migrate:
	cd backend && $(PY) -m alembic upgrade head

docker-build-runners:
	docker build -t partspilot-runner-python:latest sandboxes/python-runner
	docker build -t partspilot-runner-node:latest sandboxes/node-runner
	docker build -t partspilot-runner-embedded:latest sandboxes/embedded-runner

run-backend: migrate
	cd backend && $(PY) -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app

run-frontend:
	cd frontend && npm run dev

dev:
	@echo "Backend: http://localhost:8000/docs   Frontend: http://localhost:5173   (Ctrl+C stops both)"
	@trap 'kill 0' INT TERM; $(MAKE) run-backend & $(MAKE) run-frontend & wait

build-frontend:
	cd frontend && npm run build

start: build-frontend migrate
	cd backend && $(PY) -m uvicorn app.main:app --host 0.0.0.0 --port 8000

test:
	cd backend && $(PY) -m pytest -v

test-security:
	cd backend && $(PY) -m pytest -v tests/test_sandbox_security.py

test-e2e:
	$(PY) e2e/ui_smoke_test.py

evaluate:
	$(PY) evaluation/run_evaluation.py $(ARGS)

check-gemini:
	$(PY) scripts/check_gemini.py

check-github:
	$(PY) scripts/check_github.py $(REPO)

N8N_COMPOSE = docker compose -f docker-compose.n8n.yml

n8n:
	$(N8N_COMPOSE) up -d
	@echo "n8n is starting at http://localhost:5678 (first visit: create the n8n owner account)"

n8n-setup:
	$(N8N_COMPOSE) up -d --force-recreate
	@echo "Waiting for n8n to start..."
	@sleep 15
	$(N8N_COMPOSE) exec n8n sh /partspilot/setup.sh
	$(N8N_COMPOSE) restart n8n
	@echo "Done. Student form: http://localhost:5678/form/partspilot-submit"

# Recreate the container so it picks up changes in .env
n8n-connect:
	bash scripts/connect_n8n.sh

n8n-restart:
	$(N8N_COMPOSE) up -d --force-recreate

n8n-stop:
	$(N8N_COMPOSE) down

n8n-logs:
	$(N8N_COMPOSE) logs -f --tail=100 n8n

docker-clean-sandboxes:
	docker volume prune --filter "label=partspilot=sandbox" -f
	docker container prune -f

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -prune -exec rm -rf {} +
	rm -rf frontend/dist backend/sandbox_runs
