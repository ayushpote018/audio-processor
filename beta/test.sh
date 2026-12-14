set -eu
cd "$(dirname "$0")"
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=440:duration=8" -ac 2 tone.wav
venv/bin/python -m uvicorn server:app --port 5557 &
pid=$!
trap 'kill "$pid" || true' EXIT
sleep 1
node smoke.mjs
venv/bin/python verify.py
