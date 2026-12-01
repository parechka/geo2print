#!/usr/bin/env bash
# geo2print: one-time setup on macOS (creates .venv and installs the dependencies)
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1 &&
       "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PY="$c"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "Python 3.11 or newer was not found."
    echo "Install Python from https://www.python.org/downloads/ or with Homebrew: brew install python@3.12"
    exit 1
fi
echo "Using: $("$PY" --version) ($(command -v "$PY"))"

if [ ! -x .venv/bin/python ]; then
    if ! "$PY" -m venv .venv; then
        rm -rf .venv
        if command -v uv >/dev/null 2>&1; then
            echo "python -m venv is not available; creating the environment with uv instead."
            uv venv --python "$PY" .venv
        else
            echo "Could not create the virtual environment."
            echo "Install Python from https://www.python.org/downloads/ or with Homebrew: brew install python@3.12"
            exit 1
        fi
    fi
fi
if .venv/bin/python -m pip --version >/dev/null 2>&1; then
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
else
    uv pip install --python .venv/bin/python -r requirements.txt
fi

echo
echo "Done. Start geo2print with ./launch_macos.command"
