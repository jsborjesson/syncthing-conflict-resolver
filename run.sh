#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
IMAGE_NAME="syncthing-conflict-resolver"
PORT="${PORT:-8022}"

if [ $# -lt 1 ]; then
    echo "Usage: $0 <syncthing-folder> [port]"
    echo ""
    echo "  syncthing-folder  Path to the Syncthing-synced folder to scan"
    echo "  port              Port to listen on (default: 8384, or set PORT env var)"
    exit 1
fi

FOLDER="$(cd "$1" && pwd)"
PORT="${2:-$PORT}"

# Build the image if it doesn't exist or if source files are newer
echo "Building container image..."
podman build -t "$IMAGE_NAME" "$SCRIPT_DIR"

echo ""
echo "Starting Syncthing Conflict Resolver"
echo "  Folder: $FOLDER"
echo "  URL:    http://127.0.0.1:$PORT"
echo ""

exec podman run --rm \
    -p "127.0.0.1:${PORT}:${PORT}" \
    -v "${FOLDER}:/data:z" \
    "$IMAGE_NAME" \
    --folder /data --host 0.0.0.0 --port "$PORT"
