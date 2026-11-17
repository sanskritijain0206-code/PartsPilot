.PHONY: help install test run-backend run-frontend migrate clean

PYTHON_VENV = .venv/bin/python
ALEMBIC = .venv/bin/alembic
UVICORN = .venv/bin/uvicorn
PYTEST = .venv/bin/pytest

help:
	@echo "PartsPilot Development Commands:"
	@echo "  make install       Install backend dependencies into virtualenv"
	@echo "  make test          Run backend automated test suite"
	@echo "  make migrate       Run database schema migrations"
	@echo "  make run-backend   Start the FastAPI development server"
	@echo "  make clean         Remove build artifacts and cache directories"

install:
	cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt

test:
	cd backend && $(PYTEST) -v

migrate:
	cd backend && $(ALEMBIC) upgrade head

run-backend:
	cd backend && $(UVICORN) app.main:app --host 0.0.0.0 --port 8000 --reload

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
