#!/usr/bin/env bash
# Shared implementation for the two deployment entry points. Bash 3.2 compatible.

deploy_stack() {
  local mode="$1" action=up action_set=false channel="${CORE_CHANNEL:-latest}"
  local root env_file project arg
  shift
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  for arg in "$@"; do
    case "$arg" in
      --dev) channel=dev ;;
      up|down|logs|status)
        if [[ "$action_set" == true ]]; then
          echo "Specify only one action: up, down, logs, or status." >&2
          return 2
        fi
        action="$arg"; action_set=true ;;
      -h|--help)
        echo "Usage: $(basename "$0") [--dev] [up|down|logs|status]"
        echo "Default: up with the legacy GUI (:latest). --dev selects development image tags."
        echo "ENV_FILE selects configuration; COMPOSE_PROJECT_NAME selects a separate stack."
        echo "COINCIDENCES_ANALYZER_TAG=dev selects the development analyzer independently of the GUI."
        return 0 ;;
      *) echo "Unknown argument: $arg. Use --help." >&2; return 2 ;;
    esac
  done
  case "$channel" in
    latest|dev) ;;
    *) echo "CORE_CHANNEL must be latest or dev." >&2; return 2 ;;
  esac

  local -a compose_args
  compose_args=(-f "$root/docker-compose.yml")
  if [[ "$channel" == dev ]]; then
    compose_args+=(-f "$root/docker-compose.dev.yml")
  fi
  if [[ "$mode" == virtual ]]; then
    compose_args+=(-f "$root/docker-compose.virtual.yml")
    env_file="${ENV_FILE:-$root/env/virtual.env}"
    if [[ ! -f "$env_file" && -z "${ENV_FILE:-}" ]]; then
      env_file="$root/env/virtual.env.example"
    fi
    project="${COMPOSE_PROJECT_NAME:-measurement-plane-virtual}"
    # Every virtual agent and capability uses this stack's internal broker.
    export BROKER_URL=nats://nats:4222
    export APC_DRIVER_TYPE=virtual
  else
    env_file="${ENV_FILE:-$root/.env}"
    project="${COMPOSE_PROJECT_NAME:-measurement-plane-deployment}"
  fi
  if [[ ! -f "$env_file" ]]; then
    echo "Configuration not found: $env_file" >&2
    echo "For the core: cp '$root/env/core.env.example' '$root/.env', then edit it." >&2
    return 2
  fi
  export COMPOSE_PROJECT_NAME="$project"
  # Explicit files prevent an old docker-compose.override.yml from loading.
  local -a compose
  compose=(docker compose --project-directory "$root" --project-name "$project" --env-file "$env_file" "${compose_args[@]}")
  "${compose[@]}" config --quiet
  case "$action" in
    up)
      "${compose[@]}" pull
      if [[ "$mode" == virtual ]]; then
        "$root/scripts/setup/init-supervisor-pki.sh" --virtual
      else
        "$root/scripts/setup/init-supervisor-pki.sh"
      fi
      "${compose[@]}" up -d --remove-orphans
      echo "Started $mode stack ($channel). Use $0 status or $0 logs to inspect it."
      ;;
    down) "${compose[@]}" down --remove-orphans ;;
    logs) "${compose[@]}" logs --tail 100 --follow ;;
    status) "${compose[@]}" ps --all ;;
  esac
}
