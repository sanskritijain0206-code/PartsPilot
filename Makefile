.PHONY: evaluate check-gemini check-github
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

docker-clean-sandboxes:
	docker volume prune --filter "label=partspilot=sandbox" -f
	docker container prune -f

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -prune -exec rm -rf {} +
	rm -rf frontend/dist backend/sandbox_runs
