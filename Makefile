.PHONY: help install install-backend install-frontend build-frontend test test-security test-agent docker-build-runners docker-clean-sandboxes run-backend run-frontend migrate clean

PROJECT_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VENV_BIN := $(PROJECT_ROOT)/backend/.venv/bin
PYTHON := $(VENV_BIN)/python
ALEMBIC := $(VENV_BIN)/alembic
UVICORN := $(VENV_BIN)/uvicorn
PYTEST := $(VENV_BIN)/pytest

help:
	@echo "PartsPilot Development Commands:"
	@echo "  make install                 Install all dependencies (backend venv + frontend npm)"
	@echo "  make install-backend         Install backend dependencies into virtualenv"
	@echo "  make install-frontend        Install frontend dependencies via npm"
	@echo "  make build-frontend          Compile TypeScript and build Vite production bundle"
	@echo "  make test                    Run all backend, sandbox, and agent automated tests"
	@echo "  make test-security           Run sandbox Docker security containment tests"
	@echo "  make test-agent              Run LangGraph agent core & BOM tests"
	@echo "  make docker-build-runners    Build all 3 hardened Docker runner images"
	@echo "  make docker-clean-sandboxes  Purge dangling sandbox containers and volumes"
	@echo "  make migrate                 Run database schema migrations"
	@echo "  make run-backend             Start the FastAPI backend on http://localhost:8000"
	@echo "  make run-frontend            Start the Vite React frontend on http://localhost:5173"
	@echo "  make clean                   Remove build artifacts and cache directories"

install: install-backend install-frontend

install-backend:
	cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt

install-frontend:
	cd frontend && npm install

build-frontend:
	cd frontend && npm run build

test:
	cd backend && $(PYTEST) tests -v

test-security:
	cd backend && $(PYTEST) tests/test_sandbox_security.py -v

test-agent:
	cd backend && $(PYTEST) tests/test_agent_security.py tests/test_agent_nodes.py tests/test_agent_graph.py tests/test_bom_verifier.py -v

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

run-frontend:
	cd frontend && npm run dev

clean:
	rm -rf backend/.pytest_cache backend/__pycache__ backend/app/**/__pycache__ frontend/dist
