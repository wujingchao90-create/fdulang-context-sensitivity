#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != '--fetch' ]; }; then
    echo 'Usage: sh run.sh [--fetch]' >&2
    exit 2
fi
# The course workspace can provide a pre-existing virtual environment.
if ! command -v cmake >/dev/null 2>&1; then
    for parent in .. ../..; do
        if [ -d "$parent/fdupa-lab-2026/.git" ] && [ -x "$parent/.venv/bin/cmake" ] && [ -x "$parent/.venv/bin/python3" ]; then
            PATH="$PWD/$parent/.venv/bin:$PATH"
            export PATH
            break
        fi
    done
fi
for cmd in cmake ctest python3; do
    command -v "$cmd" >/dev/null || { echo "Missing $cmd. No software has been installed." >&2; exit 1; }
done
if [ "$(uname -s)" = Darwin ] && [ -z "${SDKROOT:-}" ] && [ -d /Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk ]; then
    export SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk
fi
mkdir -p tmp
export TMPDIR="$PWD/tmp"
python3 -B check.py
python3 -B prepare.py "$@"
exec python3 -B extension/reproduce.py
