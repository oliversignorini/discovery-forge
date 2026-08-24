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

# The whole backend now type-checks, so check all of it rather than a
# services/ allowlist. The allowlist had hidden three real errors in
# assistant/views.py - the hand-rolled SSE auth path, the last place worth
# leaving unchecked.
mypy:
	$(PYTHON) -m mypy $(BACKEND)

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
