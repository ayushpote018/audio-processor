# Sur: practice studio

Local audio tool: separate vocals and instruments, change pitch and speed, cut sections and export a mix.
Everything runs on this computer; audio is never uploaded anywhere.

## Run
Double-click `Start Audio Processor.bat` (Windows) or `Start Audio Processor.command` (Mac).
It opens http://localhost:5555. See `SETUP.md` for first-time setup and releasing updates.

## Development
Python 3.9-3.13 and Node 22.12+. Run `npm ci`, then `npm run build` after any change in `src/`.
**Commit the rebuilt `dist-studio/`**: customers have no Node and update from a ZIP.
`bash test.sh` runs an end-to-end browser test (needs `npx playwright install chromium`) on port 5557.

## Notes
The API uses one in-process separation worker. Keep it loopback-only: it has no accounts, persistent projects or public-service protections. Media is held in a temporary directory until normal shutdown; new uploads clear completed sessions older than one day. Each pitch or tempo edit creates a new version for undo. Long multitrack songs can use significant RAM and disk.

Song Sa is estimated in the browser. Click Change to correct it. Target Sa shifts relative to that reference. Apply renders new audio from the unedited tracks. Mix exports include master volume and peak limiting. Float WAV masters use stereo 44.1 kHz throughout.

## Editing
Enable Cut audio and click a waveform. C splits all tracks and Shift+C splits the selected track. Select a segment and press Delete. All-track deletions close the gap and individual edits leave silence to preserve sync. Up to 100 cuts can be applied in sequence. Each edit renders a new set of temporary WAVs. Restore original splits returns to the starting mix, including muted vocals in karaoke mode. Undo also works after restoring.

Save mix exports the current mixer settings. A track download exports just that edited stem at full level in the selected format. Pending pitch and speed changes can be applied, reverted or skipped for download.
