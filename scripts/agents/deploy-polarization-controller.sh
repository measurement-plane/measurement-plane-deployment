#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/env/polarization-controller.env}"

CONTAINER_NAME="${CONTAINER_NAME:-polarization_controller}"
IMAGE_NAME="${IMAGE_NAME:-ghcr.io/measurement-plane/polarization-controller:latest}"
BROKER_URL="${BROKER_URL:-nats://localhost:4222}"
ENDPOINT="${ENDPOINT:-/polarization_controller}"
HWP_ADDR="${HWP_ADDR:-/dev/ttyUSB0}"
QWP_ADDR="${QWP_ADDR:-/dev/ttyUSB1}"
DRIVER_TYPE="${DRIVER_TYPE:-kinesis}"
OZ_PORT="${OZ_PORT:-/dev/ttyACM0}"
OZ_HOME_ON_START="${OZ_HOME_ON_START:-true}"
OZ_MOVE_TIMEOUT_S="${OZ_MOVE_TIMEOUT_S:-60}"
OZ_POSITION_TOLERANCE_DEG="${OZ_POSITION_TOLERANCE_DEG:-0.05}"
# Host folder for the locks that let several agents (e.g. Alice and Bob) share one box.
OZ_LOCK_DIR="${OZ_LOCK_DIR:-/run/lock/measurement-plane}"
OZ_CHANNEL_OFFSETS_DEG="${OZ_CHANNEL_OFFSETS_DEG:-}"
DOCKER_EXTRA_ARGS="${DOCKER_EXTRA_ARGS:-}"

source "$ROOT_DIR/scripts/lib/resource.sh"
resource_config "$@"

resource_docker_args
case "$DRIVER_TYPE" in
  virtual) ;;
  kinesis|kenesis) DOCKER_ARGS+=(--device="$HWP_ADDR" --device="$QWP_ADDR" --group-add dialout) ;;
  ozoptics)
    if [[ "$OZ_LOCK_DIR" != /* ]]; then echo "OZ_LOCK_DIR must be an absolute path." >&2; exit 2; fi
    mkdir -p "$OZ_LOCK_DIR"
    chmod 1777 "$OZ_LOCK_DIR" 2>/dev/null || true   # agents in other containers may run as other users
    DOCKER_ARGS+=(--device="$OZ_PORT" --group-add dialout -v "$OZ_LOCK_DIR:$OZ_LOCK_DIR") ;;
  *) echo "Supported drivers: kinesis, ozoptics, virtual." >&2; exit 2 ;;
esac
HWP_STAGE="${HWP_STAGE:-stage}"
QWP_STAGE="${QWP_STAGE:-stage}"
HWP_ZERO_DEG="${HWP_ZERO_DEG:-0}"
QWP_ZERO_DEG="${QWP_ZERO_DEG:-0}"
POLARIZER_VEL="${POLARIZER_VEL:-20}"
POLARIZER_ACCEL="${POLARIZER_ACCEL:-10}"
for var in BROKER_URL ENDPOINT HWP_ADDR QWP_ADDR DRIVER_TYPE HWP_STAGE QWP_STAGE HWP_ZERO_DEG QWP_ZERO_DEG POLARIZER_VEL POLARIZER_ACCEL OZ_PORT OZ_HOME_ON_START OZ_MOVE_TIMEOUT_S OZ_POSITION_TOLERANCE_DEG OZ_LOCK_DIR OZ_CHANNEL_OFFSETS_DEG; do
  DOCKER_ARGS+=(-e "$var=${!var}")
done
resource_extra_args
docker pull "$IMAGE_NAME"
resource_start
