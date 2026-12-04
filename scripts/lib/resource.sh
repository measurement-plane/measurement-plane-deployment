#!/usr/bin/env bash
# Helpers for optional, single-host resource-agent installers. Bash 3.2 compatible.

is_true() {
  case "$1" in
    1|[Tt][Rr][Uu][Ee]|[Yy][Ee][Ss]|[Oo][Nn]) return 0 ;;
    *) return 1 ;;
  esac
}

resource_config() {
  local action="${1:-up}" line key value
  if [[ "$#" -gt 1 ]]; then
    echo "Specify one action. Use --help." >&2; exit 2
  fi
  case "$action" in
    -h|--help)
      echo "Usage: $(basename "$0") [up|down|logs|status]"
      echo "ENV_FILE selects this agent's configuration (default: $ENV_FILE)."
      exit 0 ;;
    up|down|logs|status) ;;
    *) echo "Unknown action: $action. Use --help." >&2; exit 2 ;;
  esac
  if [[ ! -f "$ENV_FILE" ]]; then
    echo "Configuration not found: $ENV_FILE. Copy the matching env/agents/*.env.example first." >&2
    exit 2
  fi
  # Treat configuration as data: channels such as 1|2 and $() stay literal.
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*$ || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" != *=* ]]; then
      echo "Expected KEY=value in $ENV_FILE." >&2; exit 2
    fi
    key="${line%%=*}"
    key="${key#"${key%%[![:space:]]*}"}"
    key="${key%"${key##*[![:space:]]}"}"
    if [[ ! "$key" =~ ^[A-Z_][A-Z0-9_]*$ ]]; then
      echo "Invalid configuration key: $key" >&2; exit 2
    fi
    value="${line#*=}"
    if [[ "$value" =~ ^\".*\"$ || "$value" =~ ^\'.*\'$ ]]; then
      value="${value:1:${#value}-2}"
    fi
    export "$key=$value"
  done < "$ENV_FILE"
  case "$action" in
    down)
      docker stop "$CONTAINER_NAME"
      docker rm "$CONTAINER_NAME"
      exit 0 ;;
    logs) docker logs --tail "${LOG_TAIL:-100}" --follow "$CONTAINER_NAME"; exit 0 ;;
    status) docker ps --all --filter "name=^/${CONTAINER_NAME}$"; exit 0 ;;
  esac
}

resource_docker_args() {
  DOCKER_ARGS=(run -d --restart unless-stopped --name "$CONTAINER_NAME")
  if [[ "$BROKER_URL" == *host.docker.internal* && "$DOCKER_EXTRA_ARGS" != *host.docker.internal:host-gateway* ]]; then
    DOCKER_ARGS+=(--add-host=host.docker.internal:host-gateway)
  fi
}

resource_extra_args() {
  # Split optional flags with quote/escape support, without executing shell code.
  local input="${DOCKER_EXTRA_ARGS:-}" state=plain word='' char escaped=false started=false i
  for ((i=0; i<${#input}; i++)); do
    char="${input:i:1}"
    if [[ "$escaped" == true ]]; then
      word+="$char"; escaped=false; started=true; continue
    fi
    case "$state:$char" in
      "plain:\\"|"double:\\") escaped=true; started=true ;;
      "plain:'") state=single; started=true ;;
      'plain:"') state=double; started=true ;;
      "single:'"|'double:"') state=plain ;;
      plain:[[:space:]])
        if [[ "$started" == true ]]; then
          DOCKER_ARGS+=("$word"); word=''; started=false
        fi ;;
      *) word+="$char"; started=true ;;
    esac
  done
  if [[ "$state" != plain || "$escaped" == true ]]; then
    echo "Unclosed quote or escape in DOCKER_EXTRA_ARGS." >&2; exit 2
  fi
  if [[ "$started" == true ]]; then DOCKER_ARGS+=("$word"); fi
}

resource_start() {
  # The caller validates hardware and pulls the image before replacing this container.
  docker stop "$CONTAINER_NAME" >/dev/null 2>&1 || true
  docker rm "$CONTAINER_NAME" >/dev/null 2>&1 || true
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker "${DOCKER_ARGS[@]}" "$IMAGE_NAME"
  echo "Deployed $CONTAINER_NAME ($ENDPOINT) on $BROKER_URL."
}
