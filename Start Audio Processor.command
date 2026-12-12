#!/bin/bash
cd "$(dirname "$0")"

# Make Homebrew tools (if any) visible when launched by double-click
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# Prefer a version known to work with torch (3.9-3.13); 3.12 is the best choice
PY=""
for c in python3.12 python3.11 python3.13 python3.10 python3.9 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys;sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)' 2>/dev/null; then
        PY="$c"; break
    fi
done
if [ -z "$PY" ]; then
    echo "No supported Python found (need 3.9 to 3.13, 3.12 recommended)."
    echo "Install Python 3.12 from https://www.python.org/downloads/ and try again."
    read -n 1 -s -r -p "Press any key to close..."
    exit 1
fi

echo "Audio Processor is running. Close this window to quit."
"$PY" launcher.py
