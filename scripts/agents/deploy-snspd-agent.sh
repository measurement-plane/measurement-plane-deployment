#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/env/snspd-agent.env}"

CONTAINER_NAME="${CONTAINER_NAME:-snspd_agent}"
IMAGE_NAME="${IMAGE_NAME:-ghcr.io/measurement-plane/snspd-agent:latest}"
BROKER_URL="${BROKER_URL:-nats://localhost:4222}"
ENDPOINT="${ENDPOINT:-/snspd/fury}"
SNSPD_DRIVER_TYPE="${SNSPD_DRIVER_TYPE:-opus}"
SNSPD_TTY="${SNSPD_TTY:-/dev/ttyACM0}"
SNSPD_LOG_DIR="${SNSPD_LOG_DIR:-}"
DOCKER_EXTRA_ARGS="${DOCKER_EXTRA_ARGS:-}"

# Agent settings passed through to the container when set.
PASSTHROUGH_VARS=(
  SNSPD_NAME SNSPD_SERIAL
  SNSPD_T2K_CAL SNSPD_T40K_CAL SNSPD_T2K_THERM_CH SNSPD_T40K_THERM_CH
  SNSPD_MAX_BIAS_UA SNSPD_DEFAULT_MAX_BIAS_UA SNSPD_BIAS_RAMP_STEP_UA SNSPD_BIAS_RAMP_DELAY_S
  SNSPD_MAX_OPERATING_T_K SNSPD_GATE_S SNSPD_POLL_INTERVAL_S
  VIRTUAL_CHANNELS VIRTUAL_SEED
)

source "$ROOT_DIR/scripts/lib/resource.sh"
resource_config "$@"

# Bias limits are specific to each SNSPD unit, so real hardware has no default.
# Checked before the running container is touched.
if [[ "$SNSPD_DRIVER_TYPE" != "virtual" && -z "${SNSPD_MAX_BIAS_UA:-}" && -z "${SNSPD_DEFAULT_MAX_BIAS_UA:-}" ]]; then
  echo "Error: set SNSPD_MAX_BIAS_UA to this SNSPD unit's per-channel bias limits in uA from its datasheet, e.g. SNSPD_MAX_BIAS_UA=1=12.2,2=12.1" >&2
  exit 1
fi

resource_docker_args
if [[ "$SNSPD_DRIVER_TYPE" != virtual ]]; then
  # Resolve by-id links before replacing the running container.
  SNSPD_DEV="$(readlink -f "$SNSPD_TTY")"
  if [[ ! -e "$SNSPD_DEV" ]]; then
    echo "Error: SNSPD device $SNSPD_TTY not found." >&2
    exit 1
  fi
  DOCKER_ARGS+=(--device="$SNSPD_DEV:$SNSPD_DEV" --group-add dialout)
fi
if [[ -n "$SNSPD_LOG_DIR" ]]; then
  mkdir -p "$SNSPD_LOG_DIR"
  DOCKER_ARGS+=(-v "$SNSPD_LOG_DIR:/logs" -e SNSPD_LOG_DIR=/logs)
fi
for var in BROKER_URL ENDPOINT SNSPD_DRIVER_TYPE "${PASSTHROUGH_VARS[@]}"; do
  if [[ -n "${!var:-}" ]]; then DOCKER_ARGS+=(-e "$var=${!var}"); fi
done
resource_extra_args
docker pull "$IMAGE_NAME"
resource_start
