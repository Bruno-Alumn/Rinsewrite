#!/bin/sh
# Install the language engine Rinsewrite runs: a Python environment with
# MLX in ~/Library/Application Support/Rinsewrite/venv, and the LFM3 1.7B
# model (about 1 GB, from Hugging Face) in the usual Hugging Face cache.
#
# Run via: make engine, or Install Engine… in the app, which runs the copy
# in Rinsewrite.app/Contents/Resources/engine. Safe to run again; it only
# adds what's missing.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
if [ -f "$HERE/requirements.txt" ]; then ENGINE="$HERE"; else ENGINE="$(cd "$HERE/.." && pwd)/engine"; fi
SUPPORT="$HOME/Library/Application Support/Rinsewrite"
VENV="$SUPPORT/venv"
mkdir -p "$SUPPORT"
# While this marker exists the app waits instead of starting a half-installed engine.
# It goes only at the end, so it stays after an error or a closed window
# until running this again finishes the install. With an install that was
# already finished, it goes either way: that one still works.
if [ -x "$VENV/bin/python" ] && [ ! -e "$SUPPORT/installing" ]; then trap 'rm -f "$SUPPORT/installing"' EXIT; fi
touch "$SUPPORT/installing"

echo "Setting up Rinsewrite's engine. This takes a few minutes the first time."

if command -v uv >/dev/null 2>&1; then
    [ -x "$VENV/bin/python" ] || uv venv --python 3.12 "$VENV" -q
    uv pip install --python "$VENV/bin/python" -q --compile-bytecode -r "$ENGINE/requirements.txt"
else
    PYTHON=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3 || true)
    if [ -z "$PYTHON" ] || ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        echo "Rinsewrite needs Python 3.10 or later, or uv. Install uv from https://docs.astral.sh/uv/ and run this again."
        exit 1
    fi
    [ -x "$VENV/bin/python" ] || "$PYTHON" -m venv "$VENV"
    # A venv from uv, or one cut short while it was being made, has no pip yet.
    "$VENV/bin/python" -m pip --version >/dev/null 2>&1 || "$VENV/bin/python" -m ensurepip >/dev/null
    "$VENV/bin/python" -m pip install -q --upgrade pip
    "$VENV/bin/python" -m pip install -q -r "$ENGINE/requirements.txt"
fi

echo "Model:"
# No __pycache__ next to the engine: inside the app it breaks the code signature.
PYTHONDONTWRITEBYTECODE=1 "$VENV/bin/python" -c "import sys; sys.path.insert(0, sys.argv[1]); import engine; print(engine.model_path())" "$ENGINE"
rm -f "$SUPPORT/installing"
echo "Engine ready in $VENV. Rinsewrite starts it on its own; you can close this window."
