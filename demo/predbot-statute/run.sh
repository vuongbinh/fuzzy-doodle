#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$HERE/predbot" ]; then
  ROOT="$HERE"
else
  ROOT="$(dirname "$HERE")"
fi

if [ -z "${JAVA_HOME:-}" ] && [ -d "$HOME/data/ban-an/jdk/jdk-17.0.21.1+2" ]; then
  export JAVA_HOME="$HOME/data/ban-an/jdk/jdk-17.0.21.1+2"
fi
export _JAVA_OPTIONS="${_JAVA_OPTIONS:--Xmx512m}"

if [ -n "${PREDBOT_PYTHON:-}" ]; then
  PYTHON_BIN="$PREDBOT_PYTHON"
elif [ -x "$HOME/data/ban-an/venv/bin/python" ]; then
  PYTHON_BIN="$HOME/data/ban-an/venv/bin/python"
else
  PYTHON_BIN="$(command -v python3)"
fi

cd "$ROOT"
exec "$PYTHON_BIN" -m predbot.server "$@"
