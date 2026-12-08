#!/bin/sh
# Open the Lekhaparikska dashboards (macOS / Linux).
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then exec .venv/bin/python -m lekha ui "$@"; fi
exec python3 -m lekha ui "$@"
