#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then
  UV_BIN="$(command -v uv)"
elif [[ -x "$HOME/.local/bin/uv" ]]; then
  UV_BIN="$HOME/.local/bin/uv"
else
  echo 'First-time setup: installing uv from astral.sh (internet required)...'
  curl --fail --silent --show-error --location https://astral.sh/uv/install.sh | sh
  UV_BIN="$HOME/.local/bin/uv"
fi
echo 'Preparing the isolated Python environment. The first run may take several minutes...'
exec "$UV_BIN" run --locked --managed-python python run.py "$@"
