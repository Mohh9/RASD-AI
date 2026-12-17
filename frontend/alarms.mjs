import { byId, errors, toast } from "./ui.mjs?v=loop-20261217";

export class AlarmSound {
  constructor() {
    this.enabled = false;
    this.known = null;
    this.audio = null;
  }

  async toggle() {
    if (this.enabled) {
      this.enabled = false;
    } else {
      try {
        this.audio ??= new AudioContext();
        await this.audio.resume();
        this.enabled = this.audio.state === "running";
        if (this.enabled) this.play("smoke", true);
        else toast(errors.blocked, true);
      } catch { toast(errors.blocked, true); }
    }
    byId("sound").setAttribute("aria-pressed", String(this.enabled));
    byId("sound-text").textContent = this.enabled ? "الصوت مفعّل" : "تفعيل الصوت";
  }

  observe(incidents) {
    const open = incidents.filter(item => item.state === "open");
    const arrived = this.known ? open.filter(item => !this.known.has(item.id)) : [];
    this.known = new Set(incidents.map(item => item.id));
    if (arrived.length) this.play(arrived.some(item => item.label === "fire") ? "fire" : "smoke");
  }

  play(label, click=false) {
    if (!this.enabled || this.audio?.state !== "running") return;
    const pairs = click ? [460] : label === "fire" ? [700, 550, 700] : [470, 540];
    const start = this.audio.currentTime + 0.025;
    for (const [index, freq] of pairs.entries()) {
      const offset = start + index * 0.20;
      const tone = this.audio.createOscillator();
      const volume = this.audio.createGain();
      tone.frequency.value = freq;
      tone.type = "sine";
      volume.gain.setValueAtTime(0.001, offset);
      volume.gain.linearRampToValueAtTime(0.2, offset + 0.025);
      volume.gain.exponentialRampToValueAtTime(0.001, offset + 0.15);
      tone.connect(volume);
      volume.connect(this.audio.destination);
      tone.start(offset);
      tone.stop(offset + 0.16);
    }
  }
}
