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
DOCKER_EXTRA_ARGS="${DOCKER_EXTRA_ARGS:-}"

source "$ROOT_DIR/scripts/lib/resource.sh"
resource_config "$@"

resource_docker_args
case "$DRIVER_TYPE" in
  virtual) ;;
  kinesis|kenesis) DOCKER_ARGS+=(--device="$HWP_ADDR" --device="$QWP_ADDR" --group-add dialout) ;;
  *) echo "Supported drivers: kinesis, virtual. OZ Optics serial support is pending." >&2; exit 2 ;;
esac
HWP_STAGE="${HWP_STAGE:-stage}"
QWP_STAGE="${QWP_STAGE:-stage}"
HWP_ZERO_DEG="${HWP_ZERO_DEG:-0}"
QWP_ZERO_DEG="${QWP_ZERO_DEG:-0}"
POLARIZER_VEL="${POLARIZER_VEL:-20}"
POLARIZER_ACCEL="${POLARIZER_ACCEL:-10}"
for var in BROKER_URL ENDPOINT HWP_ADDR QWP_ADDR DRIVER_TYPE HWP_STAGE QWP_STAGE HWP_ZERO_DEG QWP_ZERO_DEG POLARIZER_VEL POLARIZER_ACCEL; do
  DOCKER_ARGS+=(-e "$var=${!var}")
done
resource_extra_args
docker pull "$IMAGE_NAME"
resource_start
