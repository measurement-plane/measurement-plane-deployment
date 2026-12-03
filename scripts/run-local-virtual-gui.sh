#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
CORE_CHANNEL="${CORE_CHANNEL:-latest}"
COMPOSE_ARGS=(-f docker-compose.local-virtual.yml)
if [[ "$CORE_CHANNEL" == "dev" ]]; then
  COMPOSE_ARGS+=(-f docker-compose.local-virtual.dev.yml)
elif [[ "$CORE_CHANNEL" != "latest" ]]; then
  echo "Unsupported CORE_CHANNEL '$CORE_CHANNEL' (expected 'latest' or 'dev')." >&2
  exit 2
fi
"$ROOT_DIR/scripts/init-supervisor-pki.sh"
docker compose "${COMPOSE_ARGS[@]}" up --build
