#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
echo "EchoRead - starting local server..."
echo "Open http://127.0.0.1:8000 after the server is ready."
exec python3 -u server.py
