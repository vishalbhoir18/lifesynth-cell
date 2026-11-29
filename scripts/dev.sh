#!/usr/bin/env bash
# Start the backend (port 8000) and the Vite dev server (port 5173). Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
lifesynth serve &
BACK=$!
trap 'kill $BACK' EXIT
npm --prefix frontend run dev
