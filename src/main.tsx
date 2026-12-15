import { estimateSa } from "./tonic";
import { useLayoutEffect, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  ArrowLeft,
  Upload,
  Mic2,
  SlidersHorizontal,
  Layers,
  Music2,
  Play,
  Pause,
  RotateCcw,
  RotateCw,
  Download,
  Sun,
  Moon,
  Volume2,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  Headphones,
  Check,
  Undo2,
  Redo2,
} from "lucide-react";
import { Player } from "./player";
import "./style.css";

const notes = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"];
const octaves = ["Lower", "Middle", "Upper"];

function TargetSa({
  sa,
  pitch,
  onSelect,
}: {
  sa: number;
  pitch: number;
  onSelect: (pitch: number) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const selected = sa < 0 ? -1 : 12 + sa + pitch;
  useLayoutEffect(() => {
    const row = strip.current!;
    const reveal = () => {
      const note = row.querySelector<HTMLElement>('[aria-pressed="true"]');
      if (!note) {
        row.scrollLeft = (row.scrollWidth - row.clientWidth) / 2;
        return;
      }
      const left = note.offsetLeft;
      if (
        left < row.scrollLeft ||
        left + note.offsetWidth > row.scrollLeft + row.clientWidth
      ) {
        row.scrollLeft = (Math.floor(selected / 12) * row.scrollWidth) / 3;
        if (
          left < row.scrollLeft ||
          left + note.offsetWidth > row.scrollLeft + row.clientWidth
        )
          row.scrollLeft = left - (row.clientWidth - note.offsetWidth) / 2;
      }
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(row);
    return () => observer.disconnect();
  }, [selected]);

  function scroll(direction: number) {
    const row = strip.current!;
    row.scrollBy({
      left: direction * Math.min(row.clientWidth, row.scrollWidth / 3),
      behavior: "smooth",
    });
  }

  return (
    <div className="target">
      Target Sa
      <div className="note-picker">
        <button aria-label="Scroll to lower notes" onClick={() => scroll(-1)}>
          <ChevronLeft />
        </button>
        <div ref={strip} className="notes" role="group" aria-label="Target Sa">
          {octaves.map((octave, group) => (
            <div className="octave" key={octave}>
              <span>{octave}</span>
              {notes.map((note, i) => {
                const position = group * 12 + i;
                return (
                  <button
                    key={note}
                    disabled={sa < 0}
                    aria-label={octave + " " + note}
                    aria-pressed={selected === position}
                    onClick={() => onSelect(position - 12 - sa)}
                  >
                    {note}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
        <button aria-label="Scroll to higher notes" onClick={() => scroll(1)}>
          <ChevronRight />
        </button>
      </div>
    </div>
  );
}

const choices = [
  [2, "Karaoke", "Separate vocals from the backing track.", Mic2],
  [4, "Four stems", "Separate vocals, drums, bass and other instruments.", Layers],
  [
    6,
    "Six stems",
    "Separate vocals, drums, bass, guitar, piano and other instruments.",
    SlidersHorizontal,
  ],
  [
    1,
    "Edit the whole song",
    "Cut sections or change pitch and speed without separating instruments.",
    Music2,
  ],
] as const;
const darkColors = [
  "#bca7ff",
  "#70e2ca",
  "#ba9cff",
  "#ffb27e",
  "#f58cbb",
  "#91c1ff",
  "#f3d575",
];
const clock = (n: number) =>
  Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
const cutTime = (t: number) => {
  const tenths = Math.round(t * 10);
  return clock(tenths / 10) + "." + (tenths % 10);
};
const api = "/api/songs/";
async function request(url: string, options?: RequestInit) {
  const r = await fetch(url, options);
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => null))?.detail ||
        "Processing failed. Try again.",
    );
  return r.json();
}
type Cut = {
  start: number;
  end: number;
  scope: string;
  action: "delete" | "keep";
};
type Marker = { at: number; scope: string };
function Wave({
  selection,
  markers,
  buffer,
  color,
  seek,
  time,
}: {
  selection?: number[];
  markers: Marker[];
  buffer: AudioBuffer;
  color: string;
  seek: (n: number) => void;
  time: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = canvas.current!,
      ctx = el.getContext("2d")!;
    const samples = buffer.getChannelData(0);
    const peaks = Array.from({ length: 400 }, (_, i) => {
      let peak = 0;
      for (
        let j = Math.floor((i * samples.length) / 400);
        j < ((i + 1) * samples.length) / 400;
        j += 4
      )
        peak = Math.max(peak, Math.abs(samples[j]));
      return peak;
    });
    const max = Math.max(0.01, ...peaks);
    ctx.clearRect(0, 0, 1600, 140);
    ctx.fillStyle = color;
    peaks.forEach((p, i) => {
      const h = 2 + (130 * p) / max;
      ctx.fillRect(i * 4, 70 - h / 2, 2.8, h);
    });
  }, [buffer, color]);
  return (
    <div
      className="wave"
      tabIndex={0}
      role="slider"
      aria-label="Seek in waveform"
      aria-valuemin={0}
      aria-valuemax={buffer.duration}
      aria-valuenow={Math.min(time, buffer.duration)}
      aria-valuetext={clock(time)}
      onKeyDown={(e) => {
        const positions: Record<string, number> = {
          ArrowLeft: time - 5,
          ArrowRight: time + 5,
          Home: 0,
          End: buffer.duration,
        };
        if (Object.hasOwn(positions, e.key)) {
          e.preventDefault();
          seek(positions[e.key]);
        }
      }}
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        seek(((e.clientX - r.left) / r.width) * buffer.duration);
      }}
    >
      {markers.map((m) => (
        <b className="split" key={m.at} style={{ left: 100 * m.at + "%" }} />
      ))}
      {selection && (
        <div
          className="highlight"
          style={{
            left: 100 * selection[0] + "%",
            width: 100 * (selection[1] - selection[0]) + "%",
          }}
        />
      )}
      <canvas ref={canvas} width="1600" height="140" />
      <i style={{ left: (time / buffer.duration) * 100 + "%" }} />
    </div>
  );
}

type Channel = { volume: number; mute: boolean; solo: boolean };
type Mix = {
  markers: Marker[];
  cuts: Cut[];
  channels: Channel[];
  master: number;
  pitch: number;
  speed: number;
  version: string;
};
function App() {
  const [player] = useState(() => new Player());
  const [version, setVersion] = useState(""),
    [latest, setLatest] = useState(""),
    [updating, setUpdating] = useState("");
  useEffect(() => {
    fetch("/api/update/check")
      .then((r) => r.json())
      .then((d) => {
        setVersion(d.current || "");
        if (d.update_available) setLatest(d.latest);
      })
      .catch(() => {});
  }, []);
  async function applyUpdate() {
    setUpdating("Installing update, restarting… this can take a few minutes.");
    try {
      const r = await fetch("/api/update/apply", { method: "POST" });
      if (!r.ok)
        throw Error(
          (await r.json().catch(() => null))?.detail || "Update failed.",
        );
    } catch (e) {
      setUpdating("");
      setError(e instanceof Error ? e.message : "Update failed.");
      return;
    }
    // The server exits and the launcher restarts it. Reload once it is back.
    let wentDown = false;
    const poll = setInterval(async () => {
      try {
        await fetch("/api/version", { cache: "no-store" });
        if (wentDown) {
          clearInterval(poll);
          location.reload();
        }
      } catch {
        wentDown = true;
      }
    }, 2000);
  }
  const [mode, setMode] = useState(2),
    [file, setFile] = useState<File>(),
    [url, setUrl] = useState("");
  const [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [drag, setDrag] = useState(false);
  const [time, setTime] = useState(0),
    [playing, setPlaying] = useState(false);
  const [history, setHistory] = useState<Mix[]>([]),
    [index, setIndex] = useState(0);
  const [compare, setCompare] = useState(false),
    [format, setFormat] = useState("wav");
  const [sa, setSa] = useState(-1);
  const [pitch, setPitch] = useState(0),
    [speed, setSpeed] = useState(1);
  const [light, setLight] = useState(
    () => localStorage.getItem("sur-theme") === "light",
  );
  const colors = light
    ? [
        "#6240aa",
        "#087966",
        "#7440be",
        "#a24c12",
        "#aa3268",
        "#2363ae",
        "#87650a",
      ]
    : darkColors;
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    localStorage.setItem("sur-theme", light ? "light" : "dark");
  }, [light]);
  const [estimated, setEstimated] = useState(-1);
  const [correcting, setCorrecting] = useState(false);
  const mix = history[index],
    tracks = player.tracks,
    duration = player.duration;
  const [cutting, setCutting] = useState(false);
  const [active, setActive] = useState("");
  const [selected, setSelected] = useState<Cut | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  const warning = useRef<HTMLDialogElement>(null);
  const single = tracks.length === 1;
  const gains = mix?.channels.map((c, i) => {
    if (compare) return i === 0 ? mix.master : 0;
    const audible = !c.mute && (c.solo || !mix.channels.some((x) => x.solo));
    return audible ? mix.master * c.volume : 0;
  });
  useEffect(() => {
    if (mix)
      tracks.forEach((t, i) =>
        t.gain.gain.setTargetAtTime(gains[i], player.ctx.currentTime, 0.01),
      );
  }, [mix, compare, tracks]);
  useEffect(() => {
    const id = setInterval(() => {
      if (player.playing && player.time >= player.duration) player.stop();
      setTime(player.time);
      setPlaying(player.playing);
    }, 40);
    return () => clearInterval(id);
  }, []);
  async function run(message: string, fn: () => Promise<void>) {
    setBusy(message);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not process file.");
    } finally {
      setBusy("");
    }
  }
  function open(f?: File) {
    if (!f) return;
    setError("");
    if (f.size > 100 * 1024 ** 2 || !f.size) {
      setError("Select a non-empty audio file up to 100 MB.");
      return;
    }
    setFile(f);
  }
  function start() {
    if (!file) return;
    player.ctx.resume();
    run("Uploading song", async () => {
      const { id } = await request(api + mode, {
        method: "POST",
        headers: { "X-Studio": "sur" },
        body: file,
      });
      const path = api + id;
      for (;;) {
        const job = await request(path + "/status");
        if (job.failed) throw Error(job.stage);
        if (job.tracks) {
          setBusy("Loading waveforms");
          await player.load(path + "/base", job.tracks);
          setUrl(path);
          const note = estimateSa(player.tracks[0].buffer);
          setSa(note);
          setEstimated(note);
          setCorrecting(note < 0);
          setHistory([
            {
              channels: tracksFor(job.tracks),
              master: 1,
              pitch: 0,
              speed: 1,
              version: "base",
              cuts: [],
              markers: [],
            },
          ]);
          break;
        }
        setBusy(job.stage);
        await new Promise((r) => setTimeout(r, 750));
      }
    });
  }
  function tracksFor(names: string[]) {
    return names.map((name, i) => ({
      volume: 1,
      mute: (i === 0 && names.length > 1) || (mode === 2 && name === "vocals"),
      solo: false,
    }));
  }
  function change(patch: Partial<Mix>, merge = false) {
    const stack = history.slice(0, index + (merge ? 0 : 1));
    stack.push({ ...mix, ...patch });
    setHistory(stack);
    setIndex(stack.length - 1);
  }
  const sliding = useRef(false);
  function slider(fn: (n: number, merge: boolean) => void) {
    return {
      onPointerDown: () => (sliding.current = false),
      onBlur: () => (sliding.current = false),
      onPointerUp: () => (sliding.current = false),
      onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
        fn(+e.target.value, sliding.current);
        sliding.current = e.target.matches(":active");
      },
    };
  }
  function channel(i: number, patch: Partial<Channel>, merge = false) {
    setCompare(false);
    change(
      {
        channels: mix.channels.map((c, k) =>
          i === k ? { ...c, ...patch } : c,
        ),
      },
      merge,
    );
  }
  async function loadVersion(version: string) {
    const ratio = player.time / duration;
    player.stop();
    await player.load(
      url + "/" + version,
      tracks.map((t) => t.name),
    );
    player.seek(ratio * player.duration);
    setSelected(null);
  }
  function restore(i: number, reset = false) {
    run("Restoring mix", async () => {
      setSelected(null);
      const target = history[i];
      if (target.version !== mix.version) await loadVersion(target.version);
      setPitch(target.pitch);
      setSpeed(target.speed);
      if (reset) {
        change(target);
        setCutting(false);
        setActive("");
        setSa(estimated);
        setCorrecting(estimated < 0);
        player.stop();
        player.seek(0);
      } else setIndex(i);
      setCompare(false);
    });
  }
  function renderEdit(
    cuts: Cut[],
    nextPitch: number,
    nextSpeed: number,
    position?: number,
    markers = mix.markers,
  ) {
    player.stop();
    run(
      position === undefined ? "Rendering pitch and tempo" : "Editing audio",
      async () => {
        const { version } = await request(url + "/edit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pitch: nextPitch, speed: nextSpeed, cuts }),
        });
        await loadVersion(version);
        change({ cuts, markers, pitch: nextPitch, speed: nextSpeed, version });
        if (position !== undefined) player.seek(position);
      },
    );
  }
  function apply() {
    renderEdit(mix.cuts, pitch, speed);
  }
  function split(scope: string) {
    if (!scope) return;
    const at = player.time / duration;
    const close = (m: Marker) => Math.abs(m.at - at) * duration < 0.05;
    if (
      at * duration < 0.05 ||
      (1 - at) * duration < 0.05 ||
      mix.markers.some(
        (m) => close(m) && (m.scope === "all" || scope === m.scope),
      )
    )
      return;
    const markers = mix.markers.filter((m) => scope !== "all" || !close(m));
    change({
      markers: [...markers, { scope, at }].sort((a, b) => a.at - b.at),
    });
    setSelected(null);
  }
  function seekTrack(name: string, n: number) {
    player.seek(n);
    if (!cutting || compare) return;
    setActive(name);
    const markers = mix.markers.filter(
      (m) => m.scope === "all" || m.scope === name,
    );
    if (!markers.length) {
      setSelected(null);
      return;
    }
    const at = n / duration;
    const before = markers.filter((m) => m.at <= at).pop();
    const after = markers.find((m) => m.at > at);
    const local = [before, after].some((m) => m && m.scope !== "all");
    setSelected({
      scope: local ? name : "all",
      start: before?.at ?? 0,
      end: after?.at ?? 1,
      action: "delete",
    });
  }
  function removeSelection() {
    if (!selected) return;
    const { start, end, scope } = selected;
    const remaining = 1 - (end - start);
    const markers: Marker[] = [];
    for (const marker of mix.markers) {
      if (scope !== "all") {
        if (marker.scope !== scope || marker.at < start || marker.at > end)
          markers.push(marker);
      } else if (marker.at < start || marker.at > end) {
        markers.push({
          ...marker,
          at:
            (marker.at < start ? marker.at : marker.at - end + start) /
            remaining,
        });
      }
    }
    if (scope === "all" && start > 0 && end < 1)
      markers.push({ scope, at: start / remaining });
    renderEdit(
      [...mix.cuts, selected],
      mix.pitch,
      mix.speed,
      Math.max(0, start * duration - 0.5),
      markers.sort((a, b) => a.at - b.at),
    );
  }
  useEffect(() => {
    if (!cutting || compare || busy) return;
    function key(e: KeyboardEvent) {
      if (
        e.repeat ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        warning.current?.open ||
        (e.target instanceof HTMLElement &&
          e.target.closest("input,select,textarea,[contenteditable]"))
      )
        return;
      if (e.key.toLowerCase() === "c") {
        e.preventDefault();
        split(e.shiftKey && !single ? active : "all");
      }
      if ((e.key === "Delete" || e.key === "Backspace") && selected) {
        e.preventDefault();
        removeSelection();
      }
      if (e.key === "Escape") setSelected(null);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function save(track: number | null = null) {
    if (dirty) {
      setPending(track);
      warning.current?.showModal();
    } else download(track);
  }
  function download(track: number | null) {
    run("Preparing download", async () => {
      const levels =
        track === null ? gains : tracks.map((_, i) => Number(i === track));
      const res = await fetch(url + "/" + mix.version + "/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format, gains: levels }),
      });
      if (!res.ok) throw Error("Export failed. Try WAV.");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      const base = (title || "song").trim().replace(/[\\/:*?"<>|]+/g, "_");
      a.download =
        "processed_" +
        base +
        (track === null ? "" : "_" + tracks[track].name) +
        "." +
        format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    });
  }
  const dirty = mix && (pitch !== mix.pitch || speed !== mix.speed);
  const title = file?.name.replace(/\.[^.]+$/, "");
  return (
    <>
      <header>
        <div>
          <strong>
            <AudioLines /> Sur
          </strong>
          {version && <small>v{version}</small>}
        </div>
        <div>
          <span>
            <i /> Local studio
          </span>
          <button
            className="theme"
            title={light ? "Switch to dark mode" : "Switch to light mode"}
            aria-label={light ? "Switch to dark mode" : "Switch to light mode"}
            onClick={() => setLight(!light)}
          >
            {light ? <Moon /> : <Sun />}
          </button>
        </div>
        {mix && (
          <div className="exportbar">
            {" "}
            <select
              value={format}
              aria-label="Format"
              onChange={(e) => setFormat(e.target.value)}
            >
              <option value="wav">WAV · 24 bit</option>
              <option value="mp3">MP3 · 320 kbps</option>
            </select>
            <button
              className="primary"
              disabled={compare || !gains.some(Boolean)}
              onClick={() => save()}
            >
              <Download /> Save mix
            </button>
          </div>
        )}
      </header>
      {latest && !updating && (
        <aside className="update" role="status">
          Update available: v{latest} (you have v{version}){" "}
          <button className="primary" onClick={applyUpdate}>
            Update now
          </button>
        </aside>
      )}
      {updating && (
        <div className="overlay" role="status">
          <LoaderCircle />
          {updating}
        </div>
      )}
      {error && (
        <aside role="alert">
          {error} <button onClick={() => setError("")}>Dismiss</button>
        </aside>
      )}
      {busy && (
        <div className="overlay" role="status">
          <LoaderCircle />
          {busy}…
        </div>
      )}
      {!mix ? (
        <main className="start">
          <div className="intro">
            <label>Practice studio</label>
            <h1>Make the song yours.</h1>
            <p>Isolate instruments, change the key and sing along.</p>
          </div>
          <div className="panel upload">
            <button
              className={"drop " + (drag ? "active" : "")}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                open(e.dataTransfer.files[0]);
              }}
              onClick={() =>
                document.querySelector<HTMLInputElement>("#file")!.click()
              }
            >
              <div className="bars">
                {Array.from({ length: 125 }, (_, i) => (
                  <i
                    key={i}
                    style={{
                      height:
                        6 +
                        Math.abs(
                          Math.cos(i * 0.132) *
                            Math.sin(i * 3.7) *
                            Math.sin(i * 0.52),
                        ) *
                          102,
                    }}
                  />
                ))}
              </div>
              <b>{file ? <Music2 /> : <Upload />}</b>
              <strong>{file ? file.name : "Drop a song here"}</strong>
              <span>
                {file ? "Choose a different file" : "or browse files"}
              </span>
              <p>MP3, WAV, FLAC, M4A, OGG · Up to 100 MB / 10 min</p>
            </button>
            <input
              hidden
              id="file"
              type="file"
              accept=".mp3,.wav,.flac,.m4a,.ogg"
              onChange={(e) => open(e.target.files?.[0])}
            />
            <h3>Choose a starting point</h3>
            <div className="choices">
              {choices.map(([id, name, desc, Icon]) => (
                <button
                  key={id}
                  className={mode === id ? "selected" : ""}
                  aria-pressed={mode === id}
                  onClick={() => setMode(id)}
                >
                  <Icon />
                  <div>
                    {name}
                    <p>{desc}</p>
                  </div>
                  {mode === id && <Check />}
                </button>
              ))}
            </div>
            <button className="primary" disabled={!file} onClick={start}>
              <Headphones /> Open studio
            </button>
          </div>
          <footer>Audio stays on this computer. Sessions are temporary.</footer>
        </main>
      ) : (
        <main>
          <div className="row wrap">
            <button
              onClick={() => {
                if (confirm("Leave this mix and open another song?"))
                  location.reload();
              }}
            >
              <ArrowLeft /> New song
            </button>
            <div className="row">
              <button
                aria-label="Undo"
                disabled={!index}
                onClick={() => restore(index - 1)}
              >
                <Undo2 />
              </button>
              <button
                aria-label="Redo"
                disabled={index === history.length - 1}
                onClick={() => restore(index + 1)}
              >
                <Redo2 />
              </button>
            </div>
          </div>
          <dialog ref={warning}>
            <h3>Pitch or speed changes are pending</h3>
            <p>
              Click Apply changes to hear the new settings before saving.
              Download anyway uses the last applied pitch and speed with your
              current cuts.
            </p>
            <div className="row wrap">
              <button onClick={() => warning.current?.close()}>Cancel</button>
              <button
                onClick={() => {
                  warning.current?.close();
                  download(pending);
                }}
              >
                Download anyway
              </button>
              <button
                className="primary"
                onClick={() => {
                  warning.current?.close();
                  apply();
                }}
              >
                Apply changes
              </button>
            </div>
          </dialog>
          <div className="row wrap song">
            <h2>{title}</h2>
            <div className="row wrap">
              <button onClick={() => restore(0, true)}>
                {single ? "Reset edits" : "Restore original splits"}
              </button>
            </div>
          </div>
          <section className="panel">
            <div className="row wrap">
              <div className="row">
                <button
                  aria-label="Back five seconds"
                  onClick={() => player.seek(time - 5)}
                >
                  <RotateCcw />5
                </button>
                <button
                  className="play"
                  aria-label={playing ? "Pause" : "Play"}
                  onClick={() => (playing ? player.stop() : player.play())}
                >
                  {playing ? <Pause /> : <Play />}
                </button>
                <button
                  aria-label="Forward five seconds"
                  onClick={() => player.seek(time + 5)}
                >
                  5<RotateCw />
                </button>
                <span>
                  {clock(time)} / {clock(duration)}
                </span>
              </div>
              {!single && (
                <button
                  aria-pressed={compare}
                  className={compare ? "selected" : ""}
                  onClick={() => setCompare(!compare)}
                >
                  {compare ? "Return to mix" : "Listen to original"}
                </button>
              )}
              <div className="row">
                <Volume2 />
                <input
                  aria-label="Master volume"
                  type="range"
                  min="0"
                  max="1"
                  step=".01"
                  value={mix.master}
                  {...slider((master, m) => change({ master }, m))}
                />
              </div>
            </div>
            {tracks.map(({ name, buffer }, i) => {
              if ((!i && !single && !compare) || (i && compare)) return null;
              const c = mix.channels[i];
              return (
                <div
                  className={
                    cutting && active === name ? "track active-track" : "track"
                  }
                  key={name}
                  style={{ "--color": colors[i] } as React.CSSProperties}
                >
                  <strong>{name}</strong>
                  {!compare && (
                    <div className="row">
                      <button
                        title={"Mute " + name}
                        aria-pressed={c.mute}
                        onClick={() =>
                          channel(i, { mute: !c.mute, solo: false })
                        }
                      >
                        M
                      </button>
                      <button
                        title={"Solo " + name}
                        aria-pressed={c.solo}
                        onClick={() =>
                          channel(i, { solo: !c.solo, mute: false })
                        }
                      >
                        S
                      </button>
                    </div>
                  )}
                  <div
                    style={{ opacity: gains[i] || cutting ? 1 : 0.35 }}
                    className="visual"
                  >
                    <Wave
                      selection={
                        cutting &&
                        !compare &&
                        selected &&
                        (selected.scope === "all" || selected.scope === name)
                          ? [selected.start, selected.end]
                          : undefined
                      }
                      markers={
                        cutting && !compare
                          ? mix.markers.filter(
                              (m) => m.scope === "all" || m.scope === name,
                            )
                          : []
                      }
                      buffer={buffer}
                      color={colors[i]}
                      time={time}
                      seek={(n) => seekTrack(name, n)}
                    />
                  </div>
                  {!compare && (
                    <div className="row">
                      <input
                        aria-label={name + " volume"}
                        type="range"
                        min="0"
                        max="1"
                        step=".01"
                        value={c.volume}
                        {...slider((volume, m) =>
                          channel(i, { volume, mute: false }, m),
                        )}
                      />
                      <span>{Math.round(100 * c.volume)}%</span>
                    </div>
                  )}
                  <button title={"Download " + name} onClick={() => save(i)}>
                    <Download />
                  </button>
                </div>
              );
            })}
            {compare ? (
              <p>Original mix with current pitch and tempo.</p>
            ) : (
              <div className="cutbar">
                <button
                  aria-pressed={cutting}
                  onClick={() => {
                    setSelected(null);
                    setCutting(!cutting);
                  }}
                >
                  {cutting ? "Done cutting" : "Cut audio"}
                </button>
                {cutting ? (
                  <>
                    <button onClick={() => split("all")}>
                      {single ? "Split" : "Split all"} <kbd>C</kbd>
                    </button>
                    {!single && (
                      <button disabled={!active} onClick={() => split(active)}>
                        Split {active || "track"} <kbd>Shift+C</kbd>
                      </button>
                    )}
                    {selected ? (
                      <>
                        <span>
                          {selected.scope === "all"
                            ? single
                              ? "Song"
                              : "All tracks"
                            : selected.scope + " only"}{" "}
                          · {cutTime(selected.start * duration)} –{" "}
                          {cutTime(selected.end * duration)}
                        </span>
                        <button className="delete" onClick={removeSelection}>
                          Delete
                        </button>
                      </>
                    ) : (
                      <p>
                        {mix.markers.length
                          ? "Click a segment to select it."
                          : "Click a waveform to place the playhead."}
                      </p>
                    )}
                  </>
                ) : (
                  <p>
                    Click a waveform to seek. M mutes a track. S plays it solo.
                  </p>
                )}
              </div>
            )}
          </section>
          <div className="tools">
            <section className="panel">
              <label>Pitch & tempo</label>
              <div className="row scales">
                <div>
                  {correcting ? (
                    <>
                      {sa < 0 ? "Sa unclear · Set Sa" : "Song Sa"}
                      <select
                        aria-label="Song Sa"
                        value={sa}
                        onChange={(e) => {
                          setSa(+e.target.value);
                          setCorrecting(false);
                        }}
                      >
                        <option disabled value={-1}>
                          Choose note
                        </option>
                        {notes.map((n, i) => (
                          <option key={n} value={i}>
                            {n}
                          </option>
                        ))}
                      </select>
                    </>
                  ) : (
                    <>
                      {sa === estimated ? "Estimated Sa" : "Song Sa"}
                      <button
                        className="note"
                        title="Correct song Sa"
                        onClick={() => setCorrecting(true)}
                      >
                        {notes[sa]} <small>Change</small>
                      </button>
                    </>
                  )}
                </div>
                <TargetSa sa={sa} pitch={pitch} onSelect={setPitch} />
              </div>
              <div className="row adjust">
                <span>Speed · {speed}×</span>
                <input
                  aria-label="Speed"
                  type="range"
                  min=".5"
                  max="2"
                  step=".05"
                  value={speed}
                  onChange={(e) => setSpeed(+e.target.value)}
                />
              </div>
              <button className="primary" disabled={!dirty} onClick={apply}>
                {dirty ? "Apply changes" : "Applied"}
              </button>
              {dirty && (
                <button
                  onClick={() => {
                    setPitch(mix.pitch);
                    setSpeed(mix.speed);
                  }}
                >
                  Revert to last applied
                </button>
              )}
            </section>
          </div>
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
