# Sur local beta

Run Start Beta.command on macOS and open http://127.0.0.1:5556/beta/.
Use Python 3.13, Node 22.12+ and FFmpeg with libmp3lame. First setup requires network access for packages and any missing Demucs weights. Source audio is processed locally. Stop with Ctrl+C. The desktop app in the repository root is independent.

Run npm ci and npm run build after frontend changes. Run npx playwright install chromium and bash test.sh to exercise karaoke and downloads with a generated sine wave. The smoke test uses port 5557.

The API uses one in-process separation worker. Keep it loopback-only. It has no accounts, persistent projects or public service protections. The server holds media in a temporary directory until normal shutdown. New uploads clear completed sessions older than one day. Each pitch or tempo edit creates a new version for undo. Long multitrack songs can consume significant RAM and disk.

Song Sa is estimated in the browser. Click Change to correct it. Target Sa shifts relative to that reference. Apply renders new audio from the unedited tracks. Mix exports include master volume and peak limiting. Float WAV masters use stereo 44.1 kHz throughout.

## Editing
Enable Cut audio and click a waveform. C splits all tracks and Shift+C splits the selected track. Select a segment and press Delete. All-track deletions close the gap and individual edits leave silence to preserve sync. Up to 100 cuts can be applied in sequence. Each edit renders a new set of temporary WAVs. Restore original splits returns to the starting mix, including muted vocals in karaoke mode. Undo also works after restoring.

Save mix exports the current mixer settings. A track download exports just that edited stem at full level in the selected format. Pending pitch and speed changes can be applied, reverted or skipped for download.
