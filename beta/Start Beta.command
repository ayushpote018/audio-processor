#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v ffmpeg >/dev/null; then
    echo "Install FFmpeg before running Sur."
    exit 1
fi
if [[ ! -f dist-studio/index.html ]]; then
    [[ -x node_modules/.bin/vite ]] || npm ci
    npm run build
fi
if [[ ! -f venv/bin/uvicorn ]]; then
    python3 -m venv venv
    venv/bin/python -m pip install -r requirements.txt
fi
echo 'Open http://127.0.0.1:5556/beta/ in your browser'
exec venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 5556
