.PHONY: help install test test-security docker-build-runners docker-clean-sandboxes run-backend run-frontend migrate clean

PYTHON_VENV = .venv/bin/python
ALEMBIC = .venv/bin/alembic
UVICORN = .venv/bin/uvicorn
PYTEST = .venv/bin/pytest

help:
	@echo "PartsPilot Development Commands:"
	@echo "  make install                 Install backend dependencies into virtualenv"
	@echo "  make test                    Run all backend and sandbox tests"
	@echo "  make test-security           Run sandbox Docker security containment tests"
	@echo "  make docker-build-runners    Build all 3 hardened Docker runner images"
	@echo "  make docker-clean-sandboxes  Purge dangling sandbox containers and volumes"
	@echo "  make migrate                 Run database schema migrations"
	@echo "  make run-backend             Start the FastAPI development server"
	@echo "  make clean                   Remove build artifacts and cache directories"

install:
	cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt

test:
	cd backend && $(PYTEST) -v

test-security:
	cd backend && $(PYTEST) -v tests/test_sandbox_security.py

docker-build-runners:
	@echo "Building Python runner image..."
	docker build -t partspilot-runner-python:latest sandboxes/python-runner
	@echo "Building Node runner image..."
	docker build -t partspilot-runner-node:latest sandboxes/node-runner
	@echo "Building Embedded runner image..."
	docker build -t partspilot-runner-embedded:latest sandboxes/embedded-runner

docker-clean-sandboxes:
	@echo "Cleaning dangling sandbox volumes..."
	docker volume prune --filter "label=partspilot=sandbox" -f
	@echo "Cleaning exited containers..."
	docker container prune -f

migrate:
	cd backend && $(ALEMBIC) upgrade head

run-backend:
	cd backend && $(UVICORN) app.main:app --host 0.0.0.0 --port 8000 --reload

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
