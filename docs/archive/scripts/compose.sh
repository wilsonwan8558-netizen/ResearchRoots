#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Homebrew installs plugins separately. Keep personal Docker config untouched.
if ! docker buildx version >/dev/null 2>&1 && [ -x /opt/homebrew/opt/docker-buildx/bin/docker-buildx ]; then
  if [ -z "${DOCKER_HOST:-}" ]; then
    DOCKER_HOST=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
    export DOCKER_HOST
  fi
  DOCKER_CONFIG="${TMPDIR:-/tmp}/researchroots-docker-cli-$(id -u)"
  export DOCKER_CONFIG
  mkdir -p "$DOCKER_CONFIG/cli-plugins"
  ln -sf /opt/homebrew/opt/docker-buildx/bin/docker-buildx "$DOCKER_CONFIG/cli-plugins/docker-buildx"
fi
if docker compose version >/dev/null 2>&1; then
  exec docker compose "$@"
fi
exec docker-compose "$@"
