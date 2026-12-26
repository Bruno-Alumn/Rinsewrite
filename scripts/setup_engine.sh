#!/bin/sh
# Install the language engine Rinsewrite runs: a Python environment with
# MLX in ~/Library/Application Support/Rinsewrite/venv, and the LFM3 1.7B
# model (about 1 GB, from Hugging Face) in the usual Hugging Face cache.
#
# Run via: make engine, or Install Engine… in the app, which runs the copy
# in Rinsewrite.app/Contents/Resources/engine. Safe to run again; it only
# adds what's missing and updates what requirements.txt pins differently.
#
# Python and its packages are installed by uv. A Mac without uv gets the
# release below from GitHub, checked against its SHA-256, in the same
# Application Support folder; nothing outside it or uv's cache is changed.
set -eu

UV_VERSION=0.13.7
UV_SHA256=81b811b57e4624df7ed3aac148e0359100d9962f3d9dce00aec533dc2e086731

# MLX, which runs the model, exists only for Apple silicon.
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
    echo "Rinsewrite needs a Mac with Apple silicon (M1 or later); this one has an Intel processor."
    exit 1
fi

HERE=$(cd "$(dirname "$0")" && pwd)
if [ -f "$HERE/requirements.txt" ]; then ENGINE="$HERE"; else ENGINE="$(cd "$HERE/.." && pwd)/engine"; fi
SUPPORT="$HOME/Library/Application Support/Rinsewrite"
VENV="$SUPPORT/venv"
mkdir -p "$SUPPORT"
# While this marker exists the app waits instead of starting a half-installed engine.
# It goes only at the end, so it stays after an error or a closed window
# until running this again finishes the install. With an install that was
# already finished, it goes either way: that one still works.
if [ -x "$VENV/bin/python" ] && [ ! -e "$SUPPORT/installing" ]; then WORKED=1; else WORKED=0; fi
finish() {
    status=$?
    [ "$WORKED" = 0 ] || rm -f "$SUPPORT/installing"
    [ "$status" = 0 ] || echo "
Rinsewrite's engine isn't set up yet. If the lines above mention the network,
check your connection. Then choose Install Engine… in Rinsewrite again; it
continues where this stopped."
}
trap finish EXIT
touch "$SUPPORT/installing"
# The app doesn't see what this terminal's shell sets, and looks for the model
# in the usual place.
unset HF_HUB_CACHE HF_HUB_OFFLINE

echo "Setting up Rinsewrite's engine. This takes a few minutes the first time."

UV=$(command -v uv || true)
if [ -z "$UV" ]; then
    UV="$SUPPORT/uv/uv"
    # Python goes next to it rather than in uv's folder in your home folder.
    export UV_PYTHON_INSTALL_DIR="$SUPPORT/python"
    if [ ! -x "$UV" ]; then
        echo "1/4 Downloading uv $UV_VERSION, the tool that installs Python, from github.com/astral-sh/uv (about 20 MB)."
        echo "    It goes in $SUPPORT/uv and nowhere else."
        TMP=$(mktemp -d)
        curl -fL --proto '=https' --progress-bar -o "$TMP/uv.tar.gz" \
            "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz"
        if [ "$(shasum -a 256 "$TMP/uv.tar.gz" | cut -d ' ' -f 1)" != "$UV_SHA256" ]; then
            rm -rf "$TMP"
            echo "The download isn't the file uv published (its SHA-256 differs), so it wasn't used."
            exit 1
        fi
        # Unpacked elsewhere and moved, so an interrupted one doesn't leave half a uv behind.
        tar -xzf "$TMP/uv.tar.gz" -C "$TMP" --strip-components 1
        mkdir -p "$SUPPORT/uv"
        mv "$TMP/uv" "$UV"
        rm -rf "$TMP"
    else
        echo "1/4 uv is already here."
    fi
else
    echo "1/4 Using the uv already on this Mac ($UV)."
fi
# A Python of uv's own: one from Homebrew disappears with Homebrew's next
# update, and the engine with it.
export UV_PYTHON_PREFERENCE=only-managed

# A Python that no longer runs (what it was made from is gone, or making it
# was cut short) can't be repaired; make it again.
if [ -d "$VENV" ] && ! "$VENV/bin/python" -c '' 2>/dev/null; then rm -rf "$VENV"; fi
if [ ! -x "$VENV/bin/python" ]; then
    echo "2/4 Installing Python 3.12 for Rinsewrite only."
    "$UV" venv --python 3.12 "$VENV" -q
else
    echo "2/4 Python is already here."
fi
echo "3/4 Installing MLX and the other Python packages (a few hundred MB, from pypi.org)."
"$UV" pip install --python "$VENV/bin/python" --compile-bytecode -r "$ENGINE/requirements.txt"

echo "4/4 Downloading the model from huggingface.co (about 1 GB) unless it's already here:"
# No __pycache__ next to the engine: inside the app it breaks the code signature.
PYTHONDONTWRITEBYTECODE=1 "$VENV/bin/python" -c "import sys; sys.path.insert(0, sys.argv[1]); import engine; print(engine.model_path())" "$ENGINE"
rm -f "$SUPPORT/installing"
echo "Engine ready in $VENV. Rinsewrite starts it on its own; you can close this window."
