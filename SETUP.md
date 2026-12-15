# Audio Processor: Setup & Updates

## One-time setup (on the user's computer)

1. Install **Python 3.12** from https://www.python.org/downloads/ (3.9 to 3.13 work;
   **3.14 is NOT supported yet**: PyTorch has no build for it. A newer Python can stay installed alongside.)
   - Windows: tick **"Add python.exe to PATH"** in the installer.
2. On GitHub, click **Code → Download ZIP**, then unzip it somewhere permanent
   (e.g. Documents). Do NOT `git clone`: a `.git` folder disables in-app updates.
3. Double-click the launcher:
   - **Mac:** `Start Audio Processor.command`
     (first time: right-click → Open → Open. If it says permission denied, run
     `chmod +x "Start Audio Processor.command"` once in Terminal.)
   - **Windows:** `Start Audio Processor.bat`
     (SmartScreen: More info → Run anyway.)
4. The first launch takes several minutes: it creates a private `venv` and
   downloads ~2 GB of libraries (internet required). The browser opens by
   itself at http://localhost:5555 when ready.
5. The first separation downloads the Demucs model (~80 MB) once.
   After that everything works offline. Separation is slow on computers
   without a GPU (a few minutes per song).

Daily use: double-click the launcher. Close its window to quit.

## Releasing an update (developer)

1. Make changes, bump the number in `VERSION` (e.g. `1.0.1`).
2. `git add -A && git commit -m "..." && git push`
3. The next time she opens the app, a yellow banner shows "Update available".
   Clicking **Update now** downloads the new code, restarts the app, and
   reloads the page. If `requirements.txt` changed, the launcher reinstalls
   dependencies automatically on restart.

**If you change anything in `src/`**, run `npm run build` and commit `dist-studio/`
too. She has no Node, so the update ZIP must contain the built frontend.

Songs are held in a temporary folder and cleared when the app closes.
