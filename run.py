#!/usr/bin/env python3
"""Entry point for the Syncthing Conflict Resolver."""

import argparse
import os
import secrets
import sys


def main():
    parser = argparse.ArgumentParser(
        description="Syncthing Conflict Resolver - Web UI for resolving sync conflicts"
    )
    parser.add_argument(
        "--folder",
        required=True,
        help="Path to the Syncthing-synced folder to scan for conflicts",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8384,
        help="Port to listen on (default: 8384)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host to bind to (default: 127.0.0.1, localhost only)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable Flask debug mode (do not use in production)",
    )

    args = parser.parse_args()

    # Validate folder exists
    folder = os.path.realpath(args.folder)
    if not os.path.isdir(folder):
        print(f"Error: folder does not exist: {folder}", file=sys.stderr)
        sys.exit(1)

    # Set configuration via environment before importing app
    os.environ["SCR_FOLDER"] = folder
    os.environ["SCR_SECRET_KEY"] = secrets.token_hex(32)

    from app import create_app

    app = create_app()

    print(f"Syncthing Conflict Resolver")
    print(f"  Scanning folder: {folder}")
    print(f"  Listening on:    http://{args.host}:{args.port}")
    print()

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
