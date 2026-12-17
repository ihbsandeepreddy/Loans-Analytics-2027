#!/bin/sh
# Open the Lekhaparikska desktop app (React) in your browser (macOS / Linux).
cd "$(dirname "$0")"
if [ ! -f desktop/dist/index.html ]; then
  (cd desktop && npm install --no-audit --no-fund && npm run build) || exit 1
fi
if [ -x .venv/bin/python ]; then exec .venv/bin/python -m lekha desktop "$@"; fi
exec python3 -m lekha desktop "$@"
