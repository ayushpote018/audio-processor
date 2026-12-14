export type Track = { name: string; buffer: AudioBuffer; gain: GainNode };

export class Player {
  ctx = new AudioContext({ sampleRate: 44100 });
  tracks: Track[] = [];
  sources: AudioBufferSourceNode[] = [];
  position = 0;
  startTime = 0;

  get duration() {
    return this.tracks[0]?.buffer.duration || 0;
  }
  get playing() {
    return !!this.sources.length;
  }
  get time() {
    if (!this.playing) return this.position;
    const elapsed =
      this.position + Math.max(0, this.ctx.currentTime - this.startTime);
    return Math.min(elapsed, this.duration);
  }
  stop() {
    this.position = this.time;
    for (const node of this.sources) {
      node.stop();
      node.disconnect();
    }
    this.sources = [];
  }
  play() {
    this.stop();
    this.ctx.resume();

    if (this.position >= this.duration) this.position = 0;
    this.startTime = this.ctx.currentTime + 0.035;
    this.sources = this.tracks.map(({ buffer, gain }) => {
      const node = this.ctx.createBufferSource();
      node.buffer = buffer;

      node.connect(gain);
      node.start(this.startTime, this.position);
      return node;
    });
  }
  seek(value: number) {
    const resume = this.playing;
    this.stop();
    this.position = Math.max(0, Math.min(this.duration, value));
    if (resume) this.play();
  }
  async load(url: string, names: string[]) {
    const tracks = await Promise.all(
      names.map(async (name) => {
        const response = await fetch(url + "/" + name);
        if (!response.ok) throw Error("Could not load the audio.");
        const buffer = await this.ctx.decodeAudioData(
          await response.arrayBuffer(),
        );
        const gain = this.ctx.createGain();
        gain.connect(this.ctx.destination);
        return { name, buffer, gain };
      }),
    );
    this.stop();
    this.tracks.forEach((track) => track.gain.disconnect());
    this.tracks = tracks;
    this.position = 0;
  }
}
