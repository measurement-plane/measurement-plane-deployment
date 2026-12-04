#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/env/detection-agent.env}"

CONTAINER_NAME="${CONTAINER_NAME:-detection_agent_container}"
IMAGE_NAME="${IMAGE_NAME:-ghcr.io/measurement-plane/detection-agent:latest}"
BROKER_URL="${BROKER_URL:-nats://localhost:4222}"
ENDPOINT="${ENDPOINT:-/timetagger/alice}"
TT_TYPE="${TT_TYPE:-swabian}"
TT_SERIAL="${TT_SERIAL:-2138000XI2}"
PPS_CHANNEL="${PPS_CHANNEL:-8}"
TT_CHANNELS="${TT_CHANNELS:-1|2|3|4|5|6|7|8}"
MAX_EVENTS="${MAX_EVENTS:-10000000}"
BUFFER_SECONDS="${BUFFER_SECONDS:-10}"
VIRTUAL_SECONDS="${VIRTUAL_SECONDS:-20}"
VIRTUAL_EVENTS_PER_SECOND="${VIRTUAL_EVENTS_PER_SECOND:-500000}"
VIRTUAL_SEED="${VIRTUAL_SEED:-12345}"
VIRTUAL_DATASET_FILE="${VIRTUAL_DATASET_FILE:-}"
TT_TRIGGER_LEVELS="${TT_TRIGGER_LEVELS:-1=0.5,2=0.5,3=0.5,4=0.5,5=0.5,6=0.5,7=0.5,8=0.5}"
TT_EVENT_DIVIDERS="${TT_EVENT_DIVIDERS:-1=10,2=10,3=10,4=10}"
TT_DEAD_TIMES="${TT_DEAD_TIMES:-}"
TT_DELAYS="${TT_DELAYS:-}"
DOCKER_EXTRA_ARGS="${DOCKER_EXTRA_ARGS:-}"
TIMETAGGER_USB_AUTO_ATTACH="${TIMETAGGER_USB_AUTO_ATTACH:-true}"
TIMETAGGER_USB_HARDWARE_ID="${TIMETAGGER_USB_HARDWARE_ID:-151f:0023}"
TIMETAGGER_USB_READY_TIMEOUT="${TIMETAGGER_USB_READY_TIMEOUT:-15}"
FOLLOW_LOGS="${FOLLOW_LOGS:-false}"
LOG_TAIL="${LOG_TAIL:-100}"

source "$ROOT_DIR/scripts/lib/resource.sh"
resource_config "$@"

is_windows_shell() {
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) return 0 ;;
    *) return 1 ;;
  esac
}

ensure_windows_timetagger_attached() {
  local device_line vendor_id product_id attempt

  if ! is_windows_shell || [[ "$TT_TYPE" != [Ss][Ww][Aa][Bb][Ii][Aa][Nn] ]] || ! is_true "$TIMETAGGER_USB_AUTO_ATTACH"; then
    return
  fi

  if ! command -v usbipd.exe >/dev/null 2>&1; then
    echo "Error: usbipd-win is required to expose the Time Tagger to Docker Desktop."
    exit 1
  fi

  device_line="$(usbipd.exe list 2>/dev/null | tr -d '\r' | grep -i "$TIMETAGGER_USB_HARDWARE_ID" || true)"
  if [[ -z "$device_line" ]]; then
    echo "Error: no Time Tagger USB device with hardware ID $TIMETAGGER_USB_HARDWARE_ID was found."
    exit 1
  fi

  if [[ "$device_line" == *"Attached"* ]]; then
    echo "Time Tagger USB device is already attached to Docker Desktop."
  else
    if [[ "$device_line" == *"Not shared"* ]]; then
      echo "Error: the Time Tagger USB device has not been shared with usbipd-win."
      echo "Run this once from an Administrator PowerShell, then retry:"
      echo "  usbipd bind --hardware-id $TIMETAGGER_USB_HARDWARE_ID"
      exit 1
    fi

    echo "Attaching Time Tagger USB device $TIMETAGGER_USB_HARDWARE_ID to Docker Desktop..."
    if ! usbipd.exe attach --wsl --hardware-id "$TIMETAGGER_USB_HARDWARE_ID"; then
      echo "Error: failed to attach the Time Tagger to Docker Desktop."
      echo "Confirm Docker Desktop is running, then retry."
      exit 1
    fi
  fi

  vendor_id="${TIMETAGGER_USB_HARDWARE_ID%%:*}"
  product_id="${TIMETAGGER_USB_HARDWARE_ID##*:}"
  echo "Waiting for the Time Tagger device node to become visible in Docker..."
  for ((attempt = 1; attempt <= TIMETAGGER_USB_READY_TIMEOUT; attempt++)); do
    if MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker run --rm --privileged \
      --entrypoint sh \
      -e USB_VENDOR_ID="$vendor_id" \
      -e USB_PRODUCT_ID="$product_id" \
      "$IMAGE_NAME" \
      -c 'for device in /sys/bus/usb/devices/*; do
            [ -r "$device/idVendor" ] || continue
            [ -r "$device/idProduct" ] || continue
            [ "$(cat "$device/idVendor")" = "$USB_VENDOR_ID" ] || continue
            [ "$(cat "$device/idProduct")" = "$USB_PRODUCT_ID" ] || continue
            exit 0
          done
          exit 1' >/dev/null 2>&1; then
      echo "Time Tagger USB device is ready in Docker."
      return
    fi
    sleep 1
  done

  echo "Error: the Time Tagger was attached, but its device node did not become ready in Docker."
  exit 1
}

resource_docker_args
if [[ "$TT_TYPE" != virtual ]]; then DOCKER_ARGS+=(--privileged); fi
for var in BROKER_URL ENDPOINT TT_TYPE TT_SERIAL PPS_CHANNEL TT_CHANNELS MAX_EVENTS BUFFER_SECONDS \
  VIRTUAL_SECONDS VIRTUAL_EVENTS_PER_SECOND VIRTUAL_SEED VIRTUAL_DATASET_FILE \
  TT_TRIGGER_LEVELS TT_EVENT_DIVIDERS TT_DEAD_TIMES TT_DELAYS; do
  DOCKER_ARGS+=(-e "$var=${!var}")
done
resource_extra_args
docker pull "$IMAGE_NAME"
ensure_windows_timetagger_attached
resource_start
if is_true "$FOLLOW_LOGS"; then
  docker logs --tail "$LOG_TAIL" --follow "$CONTAINER_NAME"
fi
