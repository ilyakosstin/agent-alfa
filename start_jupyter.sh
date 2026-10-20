#!/usr/bin/env bash
# Start JupyterLab rooted in this directory (access ./data and ./analit)
# Fixed token so the jupyter-mcp server (Claude Code) can connect
cd "$(dirname "$0")"
exec .venv/bin/jupyter lab --notebook-dir="$PWD" --ip=127.0.0.1 --port=8888 \
  --IdentityProvider.token="${JUPYTER_TOKEN:-6fa80c8c2b2d597ef88a2128b7987cc4}" "$@"
