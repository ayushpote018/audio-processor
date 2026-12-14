// Measure semitone energy in short windows distributed across the original mix.
// Profile matching estimates a tonal center, not the singer's chosen tonic.
const profiles = [
  [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
  [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
];
function normalize(values: number[]) {
  const mean = values.reduce((a, b) => a + b, 0) / 12;
  const centered = values.map((x) => x - mean);
  const length = Math.hypot(...centered) || 1;
  return centered.map((x) => x / length);
}
export function estimateSa(audio: AudioBuffer) {
  const size = 4096,
    step = 4;
  const left = audio.getChannelData(0),
    right = audio.getChannelData(audio.numberOfChannels - 1);
  if (left.length < size * step) return -1;
  const coeff = Array.from(
    { length: 60 },
    (_, n) =>
      2 *
      Math.cos(
        (2 * Math.PI * 440 * 2 ** ((n + 36 - 69) / 12) * step) /
          audio.sampleRate,
      ),
  );
  const window = Float32Array.from(
    { length: size },
    (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / size),
  );
  const frame = new Float32Array(size);
  const chroma = Array(12).fill(0);
  const count = Math.min(96, Math.ceil(left.length / (size * step)));
  for (let k = 0; k < count; k++) {
    const offset = Math.floor(
      ((left.length - size * step) * k) / Math.max(1, count - 1),
    );
    for (let i = 0; i < size; i++) {
      const j = offset + i * step;
      let sample = 0;
      for (let b = 0; b < step; b++) sample += left[j + b] + right[j + b];
      frame[i] = (sample * window[i]) / (step * 2);
    }
    const energy = Array(12).fill(0);
    coeff.forEach((c, n) => {
      // Goertzel recurrence at the equal-tempered note frequency.
      let a = 0,
        b = 0;
      for (let i = 0; i < size; i++) {
        const v = frame[i] + c * a - b;
        b = a;
        a = v;
      }
      energy[n % 12] += Math.sqrt(Math.max(0, a * a + b * b - c * a * b));
    });
    const total = energy.reduce((a, b) => a + b, 0);
    if (total > 1) energy.forEach((v, i) => (chroma[i] += v / total));
  }
  const hist = normalize(chroma);
  const scores = Array(12).fill(-1);
  for (const profile of profiles) {
    const p = normalize(profile);
    for (let root = 0; root < 12; root++) {
      scores[root] = Math.max(
        scores[root],
        p.reduce((s, v, i) => s + v * hist[(root + i) % 12], 0),
      );
    }
  }
  const best = Math.max(...scores);
  return best < 0.45 || Math.max(...chroma) < count * 0.08
    ? -1
    : scores.indexOf(best);
}
