# ─── Cassette AI — Development Makefile ───
#
# Usage:
#   make dev          Start backend + frontend, auto-init provider + tape
#   make init         Initialize provider + ingest tape (backend must be running)
#   make stop         Kill any processes on ports 8000/5173
#   make clean        Stop processes and remove generated artifacts
#
# Configuration (override via env or CLI):
#   PROVIDER=ollama  MODEL=gemma3:4b  DATA_DIR=backend/test_raw_data  TAPE=test-tape

SHELL := /bin/bash
.ONESHELL:
.PHONY: dev init stop clean clean-sys preflight

# ─── User-configurable defaults ───

PROVIDER   ?= ollama
MODEL      ?= gemma3:4b
TAPE       ?= master-tape
DATA_DIR   ?= $(CURDIR)/backend/raw_data

BACKEND_PORT  := 8000
FRONTEND_PORT := 5173
HEALTH_URL    := http://127.0.0.1:$(BACKEND_PORT)/api/status
MAX_WAIT      := 30

# ─── Pre-flight checks ───

preflight:
	@echo "── Pre-flight checks ──"
	@command -v ollama >/dev/null 2>&1 || { echo "ERROR: ollama not found. Install from https://ollama.com"; exit 1; }
	@command -v uv >/dev/null 2>&1     || { echo "ERROR: uv not found. Install from https://github.com/astral-sh/uv"; exit 1; }
	@command -v node >/dev/null 2>&1   || { echo "ERROR: node not found. Install Node.js 18+"; exit 1; }
	@if [ ! -d frontend/node_modules ]; then \
		echo "ERROR: frontend/node_modules missing. Run: cd frontend && npm install"; \
		exit 1; \
	fi
	@mkdir -p backend/raw_data
	@if [ -z "$$(ls -A $(DATA_DIR) 2>/dev/null)" ]; then \
		echo "WARNING: $(DATA_DIR) is empty. Add .txt/.md/.pdf files for ingestion."; \
	fi
	@echo "All checks passed."

# ─── Dev server (backend + frontend) ───
#
# Runs both servers in a single process group. Ctrl-C kills everything cleanly.
# The trap ensures child processes are reaped even on abnormal exit.

dev: preflight stop
	@echo "── Starting Cassette AI dev servers ──"
	@cleanup() { \
		echo; echo "── Shutting down ──"; \
		kill 0 2>/dev/null; \
		sleep 0.5; \
		lsof -ti:$(BACKEND_PORT) | xargs kill -9 2>/dev/null || true; \
		lsof -ti:$(FRONTEND_PORT) | xargs kill -9 2>/dev/null || true; \
		wait 2>/dev/null; \
		echo "All processes stopped."; \
	}; \
	trap cleanup INT TERM HUP EXIT; \
	cd backend && exec uv run python -m uvicorn server:app --reload --reload-delay 2.0 --host 127.0.0.1 --port $(BACKEND_PORT) & \
	BACKEND_PID=$$!; \
	cd frontend && npm run dev -- --port $(FRONTEND_PORT) & \
	FRONTEND_PID=$$!; \
	echo "Backend  PID: $$BACKEND_PID  → http://127.0.0.1:$(BACKEND_PORT)"; \
	echo "Frontend PID: $$FRONTEND_PID → http://localhost:$(FRONTEND_PORT)"; \
	echo "Swagger docs → http://127.0.0.1:$(BACKEND_PORT)/docs"; \
	echo ""; \
	( \
		elapsed=0; \
		while [ $$elapsed -lt $(MAX_WAIT) ]; do \
			if curl -sf $(HEALTH_URL) >/dev/null 2>&1; then break; fi; \
			sleep 1; elapsed=$$((elapsed + 1)); \
		done; \
		if [ $$elapsed -ge $(MAX_WAIT) ]; then \
			echo "ERROR: Backend did not start within $(MAX_WAIT)s. Run 'make init' manually."; \
		else \
			echo ""; \
			echo "── Auto-initializing: $(PROVIDER)/$(MODEL) + tape '$(TAPE)' ──"; \
			curl -sf -X POST http://127.0.0.1:$(BACKEND_PORT)/api/providers \
				-H "Content-Type: application/json" \
				-d '{"provider": "$(PROVIDER)", "model": "$(MODEL)"}' | python3 -m json.tool; \
			if [ -n "$$(ls -A $(DATA_DIR) 2>/dev/null)" ]; then \
				curl -sf -X POST http://127.0.0.1:$(BACKEND_PORT)/api/tapes \
					-H "Content-Type: application/json" \
					-d '{"name": "$(TAPE)", "dataDir": "$(DATA_DIR)"}' | python3 -m json.tool; \
				echo "Tape '$(TAPE)' ingestion started."; \
			else \
				echo "Skipping tape ingestion — $(DATA_DIR) is empty."; \
			fi; \
			echo ""; \
			echo "Ready → http://localhost:$(FRONTEND_PORT)"; \
		fi; \
	) & \
	echo "Press Ctrl-C to stop both servers."; \
	wait

# ─── Smart initialization ───
#
# Waits for the backend to become healthy, then configures the provider
# and ingests test data. Safe to re-run (idempotent — upserts, not duplicates).

init:
	@echo "── Waiting for backend on port $(BACKEND_PORT) ──"
	@elapsed=0; \
	while [ $$elapsed -lt $(MAX_WAIT) ]; do \
		if curl -sf $(HEALTH_URL) >/dev/null 2>&1; then \
			echo "Backend healthy after $${elapsed}s."; \
			break; \
		fi; \
		sleep 1; \
		elapsed=$$((elapsed + 1)); \
	done; \
	if [ $$elapsed -ge $(MAX_WAIT) ]; then \
		echo "ERROR: Backend did not start within $(MAX_WAIT)s. Check server logs."; \
		exit 1; \
	fi
	@echo ""
	@echo "── Setting provider: $(PROVIDER) / $(MODEL) ──"
	@curl -sf -X POST http://127.0.0.1:$(BACKEND_PORT)/api/providers \
		-H "Content-Type: application/json" \
		-d '{"provider": "$(PROVIDER)", "model": "$(MODEL)"}' | python3 -m json.tool
	@echo ""
	@echo "── Ingesting tape '$(TAPE)' from $(DATA_DIR) ──"
	@curl -sf -X POST http://127.0.0.1:$(BACKEND_PORT)/api/tapes \
		-H "Content-Type: application/json" \
		-d '{"name": "$(TAPE)", "dataDir": "$(DATA_DIR)"}' | python3 -m json.tool
	@echo ""
	@echo "Done. Open http://localhost:$(FRONTEND_PORT) to start chatting."

# ─── Process cleanup ───

stop:
	@echo "── Stopping processes on ports $(BACKEND_PORT) and $(FRONTEND_PORT) ──"
	@lsof -ti:$(BACKEND_PORT) | xargs kill 2>/dev/null || true
	@lsof -ti:$(FRONTEND_PORT) | xargs kill 2>/dev/null || true
	@sleep 0.5
	@echo "Ports cleared."

clean: stop
	@echo "── Cleaning generated artifacts ──"
	@rm -rf backend/.pytest_cache backend/__pycache__ backend/cassettes
	@echo "Clean."

clean-sys: stop
	@echo "── Nuclear system cleanup ──"
	@pkill -f "uvicorn server:app" 2>/dev/null && echo "  Killed uvicorn" || echo "  No uvicorn found"
	@pkill -f "vite" 2>/dev/null && echo "  Killed vite" || echo "  No vite found"
	@sem_count=$$(ls /dev/shm/sem.* 2>/dev/null | wc -l); \
	if [ "$$sem_count" -gt 0 ]; then \
		echo "  Removing $$sem_count leaked semaphore(s)..."; \
		rm -f /dev/shm/sem.*; \
	else \
		echo "  No leaked semaphores found"; \
	fi
	@echo "── System clean ──"
