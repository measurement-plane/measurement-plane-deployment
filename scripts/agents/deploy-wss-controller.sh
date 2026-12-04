#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/env/wss-controller.env}"

CONTAINER_NAME="${CONTAINER_NAME:-wss_controller}"
IMAGE_NAME="${IMAGE_NAME:-ghcr.io/measurement-plane/wss-controller:latest}"
BROKER_URL="${BROKER_URL:-nats://localhost:4222}"
ENDPOINT="${ENDPOINT:-/wss/module-1}"
DRIVER_TYPE="${DRIVER_TYPE:-serial}"
WSS_SERIAL_PORT="${WSS_SERIAL_PORT:-/dev/ttyUSB0}"
WSS_SERIAL_BAUDRATE="${WSS_SERIAL_BAUDRATE:-115200}"
WSS_COMMAND_TIMEOUT="${WSS_COMMAND_TIMEOUT:-2.0}"
DOCKER_EXTRA_ARGS="${DOCKER_EXTRA_ARGS:-}"

source "$ROOT_DIR/scripts/lib/resource.sh"
resource_config "$@"

resource_docker_args
if [[ "$DRIVER_TYPE" != virtual && "$DRIVER_TYPE" != dummy ]]; then
  DOCKER_ARGS+=(--device="$WSS_SERIAL_PORT" --group-add dialout)
fi
for var in BROKER_URL ENDPOINT DRIVER_TYPE WSS_SERIAL_PORT WSS_SERIAL_BAUDRATE WSS_COMMAND_TIMEOUT; do
  DOCKER_ARGS+=(-e "$var=${!var}")
done
resource_extra_args
docker pull "$IMAGE_NAME"
resource_start
