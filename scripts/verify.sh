#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DIR"

# Resolve python environment: local .venv, ~/.venvs/adb_mdns, or system
if [ -f "$DIR/.venv/bin/python" ]; then
  VENV_BIN="$DIR/.venv/bin"
elif [ -f "/home/steven/.venvs/adb_mdns/bin/python" ]; then
  VENV_BIN="/home/steven/.venvs/adb_mdns/bin"
elif [ -f "/home/steven/.venvs/androidtv_adb/bin/python" ]; then
  VENV_BIN="/home/steven/.venvs/androidtv_adb/bin"
else
  VENV_BIN=""
fi

echo "==> 🔤 Running Codespell spellchecker..."
if [ -n "$VENV_BIN" ] && [ -f "$VENV_BIN/codespell" ]; then
  "$VENV_BIN/codespell" --skip="./.git/*,./.pytest_cache/*,./.ruff_cache/*,*.png,*.pem,*.key,./custom_components/adb_mdns/translations/*" -L "hass,dpad,recents,ime,spake,spake2,boringssl,wrte,ser,avod"
elif command -v codespell &> /dev/null; then
  codespell --skip="./.git/*,./.pytest_cache/*,./.ruff_cache/*,*.png,*.pem,*.key,./custom_components/adb_mdns/translations/*" -L "hass,dpad,recents,ime,spake,spake2,boringssl,wrte,ser,avod"
fi

echo "==> 🔍 Running Ruff linter..."
if [ -n "$VENV_BIN" ] && [ -f "$VENV_BIN/ruff" ]; then
  "$VENV_BIN/ruff" check .
elif command -v ruff &> /dev/null; then
  ruff check .
fi

echo "==> 🧪 Running Pytest suite with coverage..."
if [ -n "$VENV_BIN" ] && [ -f "$VENV_BIN/pytest" ]; then
  PYTHONPATH="/home/steven/projects/homelab/homeassistant:$DIR" "$VENV_BIN/pytest" -v --cov=custom_components/adb_mdns --cov-report=term-missing
elif command -v uv &> /dev/null; then
  PYTHONPATH="/home/steven/projects/homelab/homeassistant:$DIR" uv run pytest -v --cov=custom_components/adb_mdns --cov-report=term-missing
else
  PYTHONPATH="/home/steven/projects/homelab/homeassistant:$DIR" pytest -v --cov=custom_components/adb_mdns --cov-report=term-missing
fi

if command -v docker &> /dev/null; then
  echo "==> 🏛️ Running official Home Assistant Hassfest validator..."
  docker run --rm -v "$DIR"://github/workspace ghcr.io/home-assistant/hassfest
  echo "==> ✅ All local verification, coverage, and Hassfest checks passed!"
else
  echo "==> ⚠️  Hassfest checks skipped (docker not found)"
  echo "==> ✅ Local verification passed (Hassfest checks skipped)"
fi
