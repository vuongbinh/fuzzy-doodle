#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$HERE/predbot" ]; then
  ROOT="$HERE"
else
  ROOT="$(dirname "$HERE")"
fi
export JAVA_HOME="${JAVA_HOME:-$HOME/data/ban-an/jdk/jdk-17.0.21.1+2}"
export _JAVA_OPTIONS="${_JAVA_OPTIONS:--Xmx512m}"
PYTHON_BIN="${PREDBOT_PYTHON:-$HOME/data/ban-an/venv/bin/python}"
cd "$ROOT"
exec "$PYTHON_BIN" -m predbot.server "$@"
