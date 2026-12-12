#!/usr/bin/env python3
import time
from flask import Flask, request, jsonify, send_file, render_template
from flask_cors import CORS
from pathlib import Path
import os
import subprocess
import librosa
import soundfile as sf
import numpy as np
from werkzeug.utils import secure_filename
import uuid
import shutil
import json
import re
import sys
import ssl
import tempfile
import threading
import webbrowser
import zipfile
import urllib.request

app = Flask(__name__)
CORS(app)

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / 'uploads'
PROCESSED_FOLDER = BASE_DIR / 'processed'
UPLOAD_FOLDER.mkdir(exist_ok=True)
PROCESSED_FOLDER.mkdir(exist_ok=True)

PORT = 5555
GITHUB_REPO = 'ayushpote018/audio-processor'
GITHUB_BRANCH = 'main'
UPDATE_EXIT_CODE = 42  # the launcher restarts the app when it sees this code


def read_version():
    try:
        return (BASE_DIR / 'VERSION').read_text().strip()
    except OSError:
        return '0.0.0'


def ensure_ffmpeg():
    """Make sure an `ffmpeg` executable is on PATH (uses the pip-bundled one if none is installed)."""
    if shutil.which('ffmpeg'):
        return
    try:
        import imageio_ffmpeg
        bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return  # no ffmpeg available; ffmpeg calls will fail with a clear error
    bin_dir = BASE_DIR / 'bin'
    bin_dir.mkdir(exist_ok=True)
    target = bin_dir / ('ffmpeg.exe' if os.name == 'nt' else 'ffmpeg')
    if not target.exists():
        shutil.copy2(str(bundled), str(target))
        target.chmod(0o755)
    os.environ['PATH'] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"


ensure_ffmpeg()


def cleanup_old_files(max_age_days=7):
    """Delete uploads/processed sessions older than max_age_days so disk usage doesn't grow forever."""
    cutoff = time.time() - max_age_days * 86400
    for folder in (UPLOAD_FOLDER, PROCESSED_FOLDER):
        for item in folder.iterdir():
            if item.name.startswith('.'):
                continue
            try:
                if item.stat().st_mtime < cutoff:
                    shutil.rmtree(item) if item.is_dir() else item.unlink()
            except OSError:
                pass

app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024

ALLOWED_EXTENSIONS = {'mp3', 'wav', 'flac', 'm4a', 'ogg'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def detect_key(audio_path):
    y, sr = librosa.load(str(audio_path), duration=30)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    chroma_mean = np.mean(chroma, axis=1)
    key_index = np.argmax(chroma_mean)
    keys = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    return keys[key_index]

def detect_bpm(audio_path):
    y, sr = librosa.load(str(audio_path), duration=30)
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    return float(np.atleast_1d(tempo)[0])

def get_waveform_data(audio_path, samples=1000):
    y, sr = librosa.load(str(audio_path), sr=None, mono=True)
    # Downsample for visualization
    hop_length = max(1, len(y) // samples)
    y_downsampled = y[::hop_length][:samples]
    return y_downsampled.tolist(), float(librosa.get_duration(y=y, sr=sr))

def run_demucs(input_path, session_dir, model, extra_args=()):
    """Run Demucs; returns the folder holding the separated tracks. Raises with Demucs' error text on failure."""
    cmd = [
        sys.executable, "-m", "demucs",
        "-n", model,
        *extra_args,
        "--mp3",
        "--mp3-bitrate", "320",
        "-o", str(session_dir),
        str(input_path)
    ]
    env = os.environ.copy()
    try:
        # Model download happens inside Demucs; python.org builds on macOS lack system CA certs
        import certifi
        env.setdefault('SSL_CERT_FILE', certifi.where())
    except ImportError:
        pass
    result = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        tail = (result.stderr or '').strip().splitlines()[-3:]
        raise RuntimeError('Demucs failed: ' + ' | '.join(tail))
    return session_dir / model / Path(input_path).stem

def separate_vocals(input_path, output_dir):
    session_id = str(uuid.uuid4())
    session_dir = output_dir / session_id
    session_dir.mkdir(exist_ok=True)
    
    separated_folder = run_demucs(input_path, session_dir, "htdemucs", ["--two-stems=vocals"])
    
    instrumental_path = session_dir / "instrumental.mp3"
    vocals_path = session_dir / "vocals.mp3"
    
    shutil.move(str(separated_folder / "no_vocals.mp3"), str(instrumental_path))
    shutil.move(str(separated_folder / "vocals.mp3"), str(vocals_path))
    
    shutil.rmtree(session_dir / "htdemucs")
    
    return session_id, instrumental_path, vocals_path

STEM_NAMES = ['vocals', 'drums', 'bass', 'guitar', 'piano', 'other']

def separate_stems(input_path, output_dir):
    """6-source separation (vocals, drums, bass, guitar, piano, other) with htdemucs_6s."""
    session_id = str(uuid.uuid4())
    session_dir = output_dir / session_id
    session_dir.mkdir(exist_ok=True)
    
    separated_folder = run_demucs(input_path, session_dir, "htdemucs_6s")
    
    for stem in STEM_NAMES:
        shutil.move(str(separated_folder / f"{stem}.mp3"), str(session_dir / f"{stem}.mp3"))
    
    shutil.rmtree(session_dir / "htdemucs_6s")
    
    return session_id

def pitch_shift_file(input_path, semitones, output_path, speed=1.0):
    y, sr = librosa.load(str(input_path), sr=None, mono=False)
    
    # Apply speed change (time stretching)
    if speed != 1.0:
        if y.ndim == 1:
            y = librosa.effects.time_stretch(y, rate=speed)
        else:
            y_stretched = []
            for channel in range(y.shape[0]):
                stretched = librosa.effects.time_stretch(y[channel], rate=speed)
                y_stretched.append(stretched)
            y = librosa.util.stack(y_stretched, axis=0)
    
    # Apply pitch shift
    if y.ndim == 1:
        y_shifted = librosa.effects.pitch_shift(y, sr=sr, n_steps=semitones)
    else:
        y_shifted = []
        for channel in range(y.shape[0]):
            shifted = librosa.effects.pitch_shift(y[channel], sr=sr, n_steps=semitones)
            y_shifted.append(shifted)
        y_shifted = librosa.util.stack(y_shifted, axis=0)
    
    temp_wav = Path(str(output_path).replace('.mp3', '_temp.wav'))
    sf.write(str(temp_wav), y_shifted.T, sr)
    
    env = os.environ.copy()
    
    cmd = [
        "ffmpeg",
        "-i", str(temp_wav),
        "-codec:a", "libmp3lame",
        "-b:a", "320k",
        "-y",
        str(output_path)
    ]
    
    subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env)
    temp_wav.unlink()

def trim_audio(input_path, output_path, start_time, end_time):
    env = os.environ.copy()
    
    cmd = [
        "ffmpeg",
        "-i", str(input_path),
        "-ss", str(start_time),
        "-to", str(end_time),
        "-codec:a", "libmp3lame",
        "-b:a", "320k",
        "-y",
        str(output_path)
    ]
    
    subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env)

def change_bpm(input_path, output_path, target_bpm):
    y, sr = librosa.load(str(input_path), sr=None, mono=False)
    
    # Detect current BPM
    if y.ndim == 1:
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    else:
        tempo, _ = librosa.beat.beat_track(y=y[0], sr=sr)
    
    tempo = float(np.atleast_1d(tempo)[0])

    # Calculate rate
    rate = target_bpm / tempo
    
    # Apply time stretch
    if y.ndim == 1:
        y_stretched = librosa.effects.time_stretch(y, rate=rate)
    else:
        y_stretched = []
        for channel in range(y.shape[0]):
            stretched = librosa.effects.time_stretch(y[channel], rate=rate)
            y_stretched.append(stretched)
        y_stretched = librosa.util.stack(y_stretched, axis=0)
    
    temp_wav = Path(str(output_path).replace('.mp3', '_temp.wav'))
    sf.write(str(temp_wav), y_stretched.T, sr)
    
    env = os.environ.copy()
    
    cmd = [
        "ffmpeg",
        "-i", str(temp_wav),
        "-codec:a", "libmp3lame",
        "-b:a", "320k",
        "-y",
        str(output_path)
    ]
    
    subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env)
    temp_wav.unlink()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file_id = str(uuid.uuid4())
        upload_path = UPLOAD_FOLDER / f"{file_id}_{filename}"
        file.save(str(upload_path))
        
        # Get waveform and duration
        waveform, duration = get_waveform_data(upload_path)
        
        return jsonify({
            'success': True,
            'file_id': file_id,
            'filename': filename,
            'waveform': waveform,
            'duration': duration
        })
    
    return jsonify({'error': 'Invalid file type'}), 400

@app.route('/get-audio-info', methods=['POST'])
def get_audio_info():
    data = request.json
    file_id = data.get('file_id')
    
    upload_files = list(UPLOAD_FOLDER.glob(f"{file_id}_*"))
    if not upload_files:
        return jsonify({'error': 'File not found'}), 404
    
    try:
        bpm = detect_bpm(upload_files[0])
        key = detect_key(upload_files[0])
        waveform, duration = get_waveform_data(upload_files[0])
        
        return jsonify({
            'success': True,
            'bpm': round(bpm, 1),
            'key': key,
            'waveform': waveform,
            'duration': duration
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/separate', methods=['POST'])
def separate():
    data = request.json
    file_id = data.get('file_id')
    
    upload_files = list(UPLOAD_FOLDER.glob(f"{file_id}_*"))
    if not upload_files:
        return jsonify({'error': 'File not found'}), 404
    
    input_path = upload_files[0]
    
    try:
        session_id, instrumental_path, vocals_path = separate_vocals(input_path, PROCESSED_FOLDER)
        
        original_file = PROCESSED_FOLDER / session_id / 'original.mp3'
        shutil.copy(str(input_path), str(original_file))
        
        original_key = detect_key(original_file)
        original_bpm = detect_bpm(original_file)
        instrumental_key = detect_key(instrumental_path)
        vocals_key = detect_key(vocals_path)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'original_key': original_key,
            'original_bpm': round(original_bpm, 1),
            'instrumental_key': instrumental_key,
            'vocals_key': vocals_key
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/separate-stems', methods=['POST'])
def separate_stems_route():
    data = request.json
    file_id = data.get('file_id')
    
    upload_files = list(UPLOAD_FOLDER.glob(f"{file_id}_*"))
    if not upload_files:
        return jsonify({'error': 'File not found'}), 404
    
    input_path = upload_files[0]
    
    try:
        session_id = separate_stems(input_path, PROCESSED_FOLDER)
        
        original_file = PROCESSED_FOLDER / session_id / 'original.mp3'
        shutil.copy(str(input_path), str(original_file))
        
        # One key for the whole song: per-stem detection is meaningless for drums/bass
        key = detect_key(original_file)
        bpm = detect_bpm(original_file)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'key': key,
            'bpm': round(bpm, 1),
            'stems': STEM_NAMES
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/detect-key', methods=['POST'])
def detect_key_route():
    data = request.json
    file_id = data.get('file_id')
    
    upload_files = list(UPLOAD_FOLDER.glob(f"{file_id}_*"))
    if not upload_files:
        return jsonify({'error': 'File not found'}), 404
    
    try:
        session_id = str(uuid.uuid4())
        session_dir = PROCESSED_FOLDER / session_id
        session_dir.mkdir(exist_ok=True)
        
        original_file = session_dir / 'original.mp3'
        shutil.copy(str(upload_files[0]), str(original_file))
        
        key = detect_key(original_file)
        bpm = detect_bpm(original_file)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'key': key,
            'bpm': round(bpm, 1),
            'track_type': 'original'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/pitch-shift', methods=['POST'])
def pitch_shift():
    data = request.json
    session_id = data.get('session_id')
    track_type = data.get('track_type')
    semitones = float(data.get('semitones', 0))
    semitones_int = int(semitones)
    
    session_dir = PROCESSED_FOLDER / session_id
    if not session_dir.exists():
        return jsonify({'error': 'Session not found'}), 404
    
    input_file = session_dir / f"{track_type}.mp3"
    output_file = session_dir / f"{track_type}_shifted_{semitones_int}.mp3"
    
    if not input_file.exists():
        return jsonify({'error': 'Track not found'}), 404
    
    if output_file.exists():
        return jsonify({'success': True, 'preview_id': f"{track_type}_shifted_{semitones_int}"})
    
    try:
        pitch_shift_file(input_file, semitones, output_file)
        return jsonify({'success': True, 'preview_id': f"{track_type}_shifted_{semitones_int}"})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/trim', methods=['POST'])
def trim():
    data = request.json
    session_id = data.get('session_id')
    track_type = data.get('track_type')
    start_time = float(data.get('start_time', 0))
    end_time = float(data.get('end_time'))
    
    session_dir = PROCESSED_FOLDER / session_id
    if not session_dir.exists():
        return jsonify({'error': 'Session not found'}), 404
    
    input_file = session_dir / f"{track_type}.mp3"
    output_file = session_dir / f"{track_type}_trimmed.mp3"
    
    if not input_file.exists():
        return jsonify({'error': 'Track not found'}), 404
    
    try:
        trim_audio(input_file, output_file, start_time, end_time)
        # Replace original with trimmed
        shutil.move(str(output_file), str(input_file))
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/change-bpm', methods=['POST'])
def change_bpm_route():
    data = request.json
    session_id = data.get('session_id')
    track_type = data.get('track_type')
    target_bpm = float(data.get('target_bpm'))
    
    session_dir = PROCESSED_FOLDER / session_id
    if not session_dir.exists():
        return jsonify({'error': 'Session not found'}), 404
    
    input_file = session_dir / f"{track_type}.mp3"
    output_file = session_dir / f"{track_type}_bpm_{int(target_bpm)}.mp3"
    
    if not input_file.exists():
        return jsonify({'error': 'Track not found'}), 404
    
    if output_file.exists():
        return jsonify({'success': True, 'filename': output_file.name})
    
    try:
        change_bpm(input_file, output_file, target_bpm)
        return jsonify({'success': True, 'filename': output_file.name})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/audio/<session_id>/<filename>')
def get_audio(session_id, filename):
    file_path = PROCESSED_FOLDER / session_id / filename
    if not file_path.exists():
        return jsonify({'error': 'File not found'}), 404
    return send_file(str(file_path), mimetype='audio/mpeg')

@app.route('/download/<session_id>/<track_type>/<semitones>/<speed>/<format>')
def download(session_id, track_type, semitones, speed, format):
    semitones_int = int(float(semitones))
    speed_float = float(speed)
    
    # Descriptive download name supplied by the client; strip characters unsafe in filenames
    base_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', request.args.get('name', '')).strip(' .')
    if not base_name:
        base_name = f"{track_type}_processed"
    
    session_dir = PROCESSED_FOLDER / session_id
    
    # Generate unique filename with speed
    final_filename = f"{track_type}_final_s{semitones_int}_sp{speed_float}.{format}"
    final_path = session_dir / final_filename
    
    # If already generated, return it
    if final_path.exists():
        return send_file(str(final_path), as_attachment=True, download_name=f"{base_name}.{format}")
    
    # Find source file (pitched or original)
    source_path = session_dir / f"{track_type}_shifted_{semitones_int}.mp3"
    if not source_path.exists():
        source_path = session_dir / f"{track_type}.mp3"
    
    if not source_path.exists():
        return jsonify({'error': 'File not found'}), 404
    
    # If speed is 1.0 and format is mp3, just return the pitched file
    if speed_float == 1.0 and format == 'mp3':
        return send_file(str(source_path), as_attachment=True, download_name=f"{base_name}.mp3")
    
    # Apply speed change or format conversion for download
    try:
        env = os.environ.copy()
        
        if speed_float != 1.0:
            # Apply speed change first
            pitch_shift_file(source_path, 0, final_path, speed=speed_float)
            source_path = final_path
        
        # Convert format if needed
        if format != 'mp3':
            format_map = {
                'wav': 'wav',
                'flac': 'flac',
                'ogg': 'libvorbis'
            }
            
            if format == 'ogg':
                codec = format_map[format]
                cmd = [
                    "ffmpeg",
                    "-i", str(source_path),
                    "-codec:a", codec,
                    "-q:a", "5",
                    "-y",
                    str(final_path)
                ]
            else:
                cmd = [
                    "ffmpeg",
                    "-i", str(source_path),
                    "-y",
                    str(final_path)
                ]
            
            subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env)
        
        return send_file(str(final_path if final_path.exists() else source_path), 
                        as_attachment=True, 
                        download_name=f"{base_name}.{format}")
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ---------------------------------------------------------------------------
# Updates (pull latest code from GitHub, then exit so the launcher restarts us)
# ---------------------------------------------------------------------------
UPDATE_SKIP = {'uploads', 'processed', 'venv', 'bin', '.git', '__pycache__', '.DS_Store'}


def _http_get(url, timeout=20):
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={'User-Agent': 'audio-processor-updater'})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def _version_tuple(v):
    return tuple(int(p) if p.isdigit() else 0 for p in re.split(r'[.\-]', v.strip()))


def fetch_latest_version():
    url = f'https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/VERSION'
    with _http_get(url) as resp:
        return resp.read().decode().strip()


@app.route('/api/version')
def api_version():
    return jsonify({'version': read_version()})


@app.route('/api/update/check')
def api_update_check():
    current = read_version()
    try:
        latest = fetch_latest_version()
    except Exception as e:
        return jsonify({'current': current, 'update_available': False, 'error': str(e)})
    return jsonify({
        'current': current,
        'latest': latest,
        'update_available': _version_tuple(latest) > _version_tuple(current),
    })


@app.route('/api/update/apply', methods=['POST'])
def api_update_apply():
    if (BASE_DIR / '.git').exists():
        return jsonify({'error': 'This is a development checkout (.git present). Update it with git pull.'}), 400
    try:
        zip_url = f'https://github.com/{GITHUB_REPO}/archive/refs/heads/{GITHUB_BRANCH}.zip'
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / 'update.zip'
            with _http_get(zip_url, timeout=120) as resp, open(zip_path, 'wb') as f:
                shutil.copyfileobj(resp, f)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(tmp)
            roots = [p for p in Path(tmp).iterdir() if p.is_dir()]
            if not roots:
                return jsonify({'error': 'Downloaded update was empty'}), 500
            src_root = roots[0]
            for src in src_root.iterdir():
                if src.name in UPDATE_SKIP:
                    continue
                dst = BASE_DIR / src.name
                if src.is_dir():
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
    except Exception as e:
        return jsonify({'error': f'Update failed: {e}'}), 500
    # Exit after the response is sent; launcher.py sees this code and restarts the app.
    threading.Timer(1.0, lambda: os._exit(UPDATE_EXIT_CODE)).start()
    return jsonify({'success': True})


def _port_in_use():
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(('127.0.0.1', PORT)) == 0


def _exit_when_parent_dies():
    """Safety net: if the launcher disappears (terminal closed), don't linger as an orphan."""
    parent = os.getppid()

    def watch():
        while True:
            time.sleep(2)
            if os.getppid() != parent:
                os._exit(0)

    threading.Thread(target=watch, daemon=True).start()


if __name__ == '__main__':
    if _port_in_use():
        print(f'Audio Processor is already running on port {PORT}. Opening it in your browser.')
        webbrowser.open(f'http://localhost:{PORT}')
        sys.exit(0)
    if os.name != 'nt' and os.environ.get('AP_LAUNCHER'):
        _exit_when_parent_dies()
    cleanup_old_files()
    if not os.environ.get('AP_NO_BROWSER'):
        threading.Timer(1.5, lambda: webbrowser.open(f'http://localhost:{PORT}')).start()
    # 127.0.0.1: only this computer can reach the app
    app.run(host='127.0.0.1', port=PORT, use_reloader=False)
