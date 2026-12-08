#!/usr/bin/env bash
# Run Kev (kev-4b, MLX) on this Mac for predict's Team News scoring. Leave it running in its own terminal.
#
# Weights live on the external SSD (KEV_HOME, default /Volumes/KINGSTON/kev):
#   $KEV_HOME/src   jaredpalmer/kev source
#   $KEV_HOME/hf    Hugging Face cache: kev-4b adapter + Qwen3.5-4B-Base (~10 GB)
# The Python env stays on the internal disk (KEV_VENV, default ~/.predict/kev-venv): exFAT breaks venvs.
#
# First-time setup:
#   git clone https://github.com/jaredpalmer/kev.git "$KEV_HOME/src" && dot_clean -m "$KEV_HOME/src"
#   (cd "$KEV_HOME/src" && UV_PROJECT_ENVIRONMENT="$KEV_VENV" uv sync --extra serve)
#   HF_HOME="$KEV_HOME/hf" "$KEV_VENV/bin/hf" download jaredpalmer/kev-4b
#   HF_HOME="$KEV_HOME/hf" "$KEV_VENV/bin/hf" download Qwen/Qwen3.5-4B-Base
set -euo pipefail

KEV_HOME="${KEV_HOME:-/Volumes/KINGSTON/kev}"
KEV_VENV="${KEV_VENV:-$HOME/.predict/kev-venv}"
KEV_RUN="${KEV_RUN:-jaredpalmer/kev-4b}"
KEV_PORT="${KEV_PORT:-8009}"

if [[ ! -d "$KEV_HOME/hf" ]]; then
  echo "kev-serve: $KEV_HOME/hf not found. Is the SSD plugged in? (set KEV_HOME if it is mounted elsewhere)" >&2
  exit 1
fi
if [[ ! -x "$KEV_VENV/bin/python" ]]; then
  echo "kev-serve: no Python env at $KEV_VENV; see first-time setup at the top of this script" >&2
  exit 1
fi

export HF_HOME="$KEV_HOME/hf"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"   # weights are already on the SSD; never re-download to the internal disk
export HF_HUB_DISABLE_SYMLINKS_WARNING=1       # exFAT has no symlinks; the cache stores plain copies

cd "$KEV_HOME/src"
exec "$KEV_VENV/bin/python" -m kev.serve --run "$KEV_RUN" --port "$KEV_PORT"
