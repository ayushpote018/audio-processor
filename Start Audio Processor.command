#!/bin/bash
cd "$(dirname "$0")"

# Make Homebrew tools (if any) visible when launched by double-click
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 is not installed. Install it from https://www.python.org/downloads/ and try again."
    read -n 1 -s -r -p "Press any key to close..."
    exit 1
fi

echo "Audio Processor is running. Close this window to quit."
python3 launcher.py
