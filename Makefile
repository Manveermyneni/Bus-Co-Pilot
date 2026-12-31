.PHONY: run pipeline api web dev test build

PYTHON ?= .venv/Scripts/python.exe

run:
	@if [ ! -f .venv/Scripts/python.exe ] && [ ! -f .venv/bin/python ]; then python -m venv .venv; fi
	@if [ -f .venv/Scripts/python.exe ]; then .venv/Scripts/python.exe -m pip install -q -r requirements.txt; else .venv/bin/python -m pip install -q -r requirements.txt; fi
	@if [ ! -d frontend/node_modules ]; then (cd frontend && npm install); fi
	@if [ ! -f frontend/dist/index.html ]; then (cd frontend && npm run build); fi
	$(PYTHON) server.py

pipeline:
	$(PYTHON) -m fleet_engine.eda
	$(PYTHON) -m fleet_engine.features
	$(PYTHON) -m fleet_engine.train
	$(PYTHON) -m fleet_engine.evaluate
	$(PYTHON) -m fleet_engine.explain
	$(PYTHON) -m fleet_engine.score

api:
	$(PYTHON) server.py

web:
	cd frontend && npm run dev

dev:
	$(PYTHON) server.py & \
	(cd frontend && npm run dev) & \
	wait

test:
	$(PYTHON) -m pytest -v

build:
	cd frontend && npm run build
