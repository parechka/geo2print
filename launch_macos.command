#!/usr/bin/env bash
# geo2print: start the local server on macOS and open http://127.0.0.1:8765 in the browser
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "geo2print is not installed yet. Run ./install_macos.command first."
    exit 1
fi
echo "Press Ctrl+C to stop geo2print."
exec .venv/bin/python server.py --open
