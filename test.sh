#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
IMAGE_NAME="syncthing-conflict-resolver"

echo "Building container image..."
podman build -t "$IMAGE_NAME" "$SCRIPT_DIR"

echo ""
echo "Running tests..."
exec podman run --rm \
    -v "${SCRIPT_DIR}":/app:z \
    -w /app \
    --entrypoint python \
    "localhost/${IMAGE_NAME}" \
    -m pytest tests/ "$@"
