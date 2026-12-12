# One command per task (ADR 0015). CI runs these same targets, never its own commands (ADR 0017).
# Everything runs in containers: the only requirement on the host is Docker.

SHELL := /bin/bash
.DEFAULT_GOAL := help

# The app container runs with the host's UID and GID (see the Dockerfile).
export HOST_UID := $(shell id -u)
export HOST_GID := $(shell id -g)

COMPOSE := docker compose
RUN := $(COMPOSE) run --rm --build -T app

# Coverage thresholds (ADR 0019). They can go up, never down: CI compares them with the base
# commit. A new core module joins COVERAGE_CORE_PATHS in the commit that creates it.
COVERAGE_MIN := 90
COVERAGE_CORE_MIN := 100
COVERAGE_CORE_PATHS := planner/*,stations/normalization.py,stations/locations.py,stations/geolocation/*,places/parsing.py,places/gazetteer.py,places/territory.py,places/resolution.py,routing/polyline.py

# Pinned tool images (ADR 0015). Dependabot does not see them: check them by hand.
UV_IMAGE := ghcr.io/astral-sh/uv:0.13.14-python3.15-trixie-slim
NODE_IMAGE := node:26.15.0
RUFF_IMAGE := ghcr.io/astral-sh/ruff:0.17.7
SHELLCHECK_IMAGE := koalaman/shellcheck:v0.12.0
ACTIONLINT_IMAGE := rhysd/actionlint:1.7.12
OSMIUM_BASE_IMAGE := debian:trixie-20261123-slim
OSMIUM_VERSION := 1.18.0-1
OSMIUM_IMAGE := optimal-fuel-stops-osmium:$(OSMIUM_VERSION)

# OpenStreetMap snapshot for the geolocation of stations (ADR 0023). Geofabrik keeps the January 1
# snapshots for years, so the committed output can be rebuilt exactly. MD5 published by Geofabrik.
OSM_SNAPSHOT := us-260101
OSM_SNAPSHOT_MD5 := 2bfeed96bef251ed2ab02817300c8f1f

SHELL_SCRIPTS := scripts/check-commit-message.sh scripts/check-ci-policy.sh \
	scripts/check-release.sh scripts/osm-extract.sh .githooks/commit-msg docker/entrypoint.sh
TOOL := docker run --rm --user $(HOST_UID):$(HOST_GID) -v $(CURDIR):/repo -w /repo

.PHONY: help up down logs shell test coverage-markdown lock lint lint-python lint-shell \
	lint-workflows format policy release-check osm-extract locate-stations export-states record-routes smoke mutation benchmark hooks

help: ## List the available targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

up: ## Build and start the API (http://localhost:8000/api/v1/docs) and its database
	$(COMPOSE) up --build

down: ## Stop the containers (the database volume is kept)
	$(COMPOSE) down

logs: ## Follow the logs of the running containers
	$(COMPOSE) logs --follow

shell: ## Open a shell in a new app container
	$(COMPOSE) run --rm --build app bash

test: ## Run the whole test suite with coverage thresholds (ADR 0017, ADR 0019)
	$(RUN) sh -c 'coverage run -m pytest && coverage report --fail-under=$(COVERAGE_MIN) && coverage report --include="$(COVERAGE_CORE_PATHS)" --fail-under=$(COVERAGE_CORE_MIN)'

coverage-markdown: ## Print the coverage table of the last test run as Markdown
	@$(COMPOSE) run --rm --no-deps -T app coverage report --format=markdown 2>/dev/null

lock: ## Update uv.lock after changing dependencies in pyproject.toml
	$(TOOL) -e UV_CACHE_DIR=/tmp/uv-cache $(UV_IMAGE) uv lock

lint: lint-python lint-shell lint-workflows ## Run every linter

lint-python: ## Lint and check the formatting of Python code
	$(TOOL) -e RUFF_NO_CACHE=true $(RUFF_IMAGE) check .
	$(TOOL) -e RUFF_NO_CACHE=true $(RUFF_IMAGE) format --check .

lint-shell: ## Lint the shell scripts
	$(TOOL) $(SHELLCHECK_IMAGE) $(SHELL_SCRIPTS)

lint-workflows: ## Lint the GitHub Actions workflows
	$(TOOL) $(ACTIONLINT_IMAGE) -no-color

format: ## Format Python code (commit the result as a separate style commit)
	$(TOOL) -e RUFF_NO_CACHE=true $(RUFF_IMAGE) format .

policy: ## Check the CI and coverage policy (ADR 0017, ADR 0019)
	scripts/check-ci-policy.sh

release-check: ## Test the pinned release tooling end to end against a local remote (ADR 0021)
	$(TOOL) -e HOME=/tmp -e npm_config_update_notifier=false $(NODE_IMAGE) scripts/check-release.sh

osm-extract: ## Download and filter the OpenStreetMap extract for geolocation (offline build, ADR 0023)
	docker build --quiet --tag $(OSMIUM_IMAGE) --build-arg BASE_IMAGE=$(OSMIUM_BASE_IMAGE) \
		--build-arg OSMIUM_VERSION=$(OSMIUM_VERSION) docker/osmium
	$(TOOL) $(OSMIUM_IMAGE) scripts/osm-extract.sh $(OSM_SNAPSHOT) $(OSM_SNAPSHOT_MD5)

locate-stations: ## Locate every station from the OSM extract and write data/ (offline build, ADR 0023)
	$(COMPOSE) run --rm --build --no-deps -T app python manage.py locate_stations --snapshot $(OSM_SNAPSHOT)

export-states: ## Write the contiguous US area used to check start and finish points (offline build, ADR 0025)
	$(COMPOSE) run --rm --build --no-deps -T app python manage.py export_states --snapshot $(OSM_SNAPSHOT)

record-routes: ## Call the public OSRM server once per route and save the test fixtures (ADR 0026)
	$(COMPOSE) run --rm --build --no-deps -T app python manage.py record_routes

smoke: ## One live call to the routing service, compared with the recording (not part of make test)
	$(COMPOSE) run --rm --build --no-deps -T app python manage.py smoke_routing

mutation: ## Mutation testing of the optimizer, slow and not part of make test (ADR 0019)
	$(COMPOSE) run --rm --build --no-deps -T app sh -c 'rm -rf mutants && mutmut run --max-children 8 && mutmut results'

benchmark: ## Measure the running server (make up) cold and cached, write docs/benchmark.md (ADR 0013)
	$(COMPOSE) run --rm --build --no-deps -T app python manage.py benchmark_routes

hooks: ## Enable the commit message hook in this clone
	git config core.hooksPath .githooks
