PYTHON := .venv/bin/python
ifeq ($(OS),Windows_NT)
	PYTHON := .venv/Scripts/python.exe
endif

BACKEND := backend
FRONTEND := frontend

.PHONY: check dev seed types lint mypy migrate-check test frontend-check

check: lint mypy migrate-check test frontend-check
	@echo "make check: all green."

lint:
	$(PYTHON) -m ruff check $(BACKEND)

mypy:
	$(PYTHON) -m mypy $(BACKEND)/discovery/services $(BACKEND)/opportunities/services \
		$(BACKEND)/prototypes/services $(BACKEND)/assistant/services $(BACKEND)/assistant/llm

migrate-check:
	cd $(BACKEND) && ../$(PYTHON) manage.py makemigrations --check --dry-run

test:
	$(PYTHON) -m pytest $(BACKEND)

frontend-check:
	cd $(FRONTEND) && npm run typecheck && npm run build

dev:
	docker compose up -d db
	cd $(BACKEND) && ../$(PYTHON) manage.py migrate
	cd $(BACKEND) && ../$(PYTHON) manage.py runserver

seed:
	docker compose up -d db
	cd $(BACKEND) && ../$(PYTHON) manage.py migrate
	cd $(BACKEND) && ../$(PYTHON) manage.py seed_demo

types:
	cd $(BACKEND) && ../$(PYTHON) manage.py spectacular --file ../$(FRONTEND)/openapi-schema.yaml
	cd $(FRONTEND) && npm run types
