#!/usr/bin/env bash
set -euo pipefail

/opt/venv/bin/python -m pip install --upgrade pip
/opt/venv/bin/pip install -e ".[dev,export,publish]"
git lfs install --skip-repo >/dev/null 2>&1 || true

echo "Ambiente pronto:"
echo "  Python:  $(/opt/venv/bin/python --version) ($(command -v python))"
echo "  Node:    $(node --version 2>/dev/null || echo 'nao instalado')"
echo "  gh:      $(gh --version 2>/dev/null | head -n 1 || echo 'nao instalado')"
echo "  sqlite3: $(sqlite3 --version)"
echo "  jq:      $(jq --version)"
echo "  git-lfs: $(git lfs version)"
