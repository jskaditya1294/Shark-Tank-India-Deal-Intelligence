# Shark Tank India Deal Intelligence — task entry points.
#
# CI invokes these same targets, so `make test` here and `make test` on the
# runner are by construction the same thing. Change how tests run in one
# place and CI follows.

# --- Shell ----------------------------------------------------------------
#
# Left alone, GNU Make uses /bin/sh on Linux and cmd.exe on Windows. That
# means a recipe using a pipeline or `rm -rf` works on CI and dies locally.
#
# Note: `bash` on a typical Windows PATH is C:\Windows\System32\bash.exe —
# the WSL launcher, NOT Git Bash. Using it would run recipes inside the WSL
# VM, where the working directory is /mnt/c/... and docker and uv are
# different binaries. So we name Git Bash explicitly.
ifeq ($(OS),Windows_NT)
    SHELL := C:/Program Files/Git/bin/bash.exe
else
    SHELL := /bin/bash
endif

# -e            abort the recipe on the first failing command
# -u            treat an unset variable as an error, not an empty string
# -o pipefail   a pipeline fails if ANY stage fails, not just the last one
# -c            read the recipe from the argument string
.SHELLFLAGS := -eu -o pipefail -c

# --- Config ---------------------------------------------------------------
#
# Pull POSTGRES_USER etc. in from .env so targets below can use them and we
# never restate a value that already lives in one place. Leading `-` means
# "don't fail if the file is missing" — `make help` should work on a fresh
# clone before .env exists.
-include .env
export

# Running `make` with no argument should teach, not do something.
.DEFAULT_GOAL := help

# Every target here is a command, not a file. Without this, a stray file
# named `test` or `check` would make Make say "nothing to be done".
.PHONY: help install up down reset ps logs psql fmt lint typecheck test check


help: ## Show this help
	@echo "Shark Tank Intel - available targets:"
	@echo ""
	@# firstword, not $(MAKEFILE_LIST): the `-include .env` above appends .env
	@# to that list, and grep prefixes matches with the filename whenever it
	@# is handed more than one file. That turns every row into "Makefile".
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(firstword $(MAKEFILE_LIST)) \
	  | sort \
	  | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'
	@echo ""


# --- Environment ----------------------------------------------------------

# The one place we use Make as it was actually designed. This is a real file
# target, not a phony one: if .env exists, Make skips the recipe entirely.
# On a fresh clone it doesn't exist, so `make up` creates it first.
.env:
	@cp .env.example .env
	@echo "Created .env from .env.example — review the values before continuing."

install: ## Install/sync Python dependencies from uv.lock
	uv sync


# --- Services -------------------------------------------------------------

up: .env ## Start Postgres and wait until it actually accepts connections
	docker compose up -d --wait

down: ## Stop services, keeping data
	docker compose down

reset: ## Stop services and DESTROY the database volume
	docker compose down -v

ps: ## Show service status and health
	docker compose ps

logs: ## Tail Postgres logs (Ctrl-C to stop)
	docker compose logs -f postgres

psql: ## Open an interactive psql shell
	docker compose exec postgres psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)


# --- Quality --------------------------------------------------------------

fmt: ## Format code with ruff
	uv run ruff format .

lint: ## Lint code with ruff
	uv run ruff check .

typecheck: ## Type-check with mypy (strict)
	uv run mypy

test: ## Run the test suite
	uv run pytest

# No recipe — just prerequisites. Make runs them in order and stops at the
# first failure. This is the target CI calls.
check: lint typecheck test ## Run lint, typecheck, and tests
