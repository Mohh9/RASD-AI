import { byId, confidence, dateStamp, decimal, esc, errors, labels, severity, stateBadge, toast } from "./ui.mjs";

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

export function renderIncidentRows(incidents) {
  if (!incidents.length) return '<p class="panel-empty">لا توجد إنذارات مطابقة.</p>';
  return incidents.map(item =>
    '<article class="incident-row"><div class="incident-source">' +
      (item.snapshot ? '<img loading="lazy" src="' + esc(item.snapshot) + '" alt="">' : "") +
      '<span><strong>' + esc(item.source) + '</strong><small>' + esc(item.site || labels[item.kind]) + '</small></span></div>' +
      '<div>' + severity(item.label) + ' ' + stateBadge(item.state) + '</div>' +
      '<time class="incident-when" datetime="' + esc(item.occurred_at) + '">' + dateStamp(item.occurred_at) + '</time>' +
      '<button class="button secondary" type="button" data-incident="' + esc(item.id) + '">التفاصيل</button></article>'
  ).join("");
}

export function renderIncidentDetails(item) {
  const target = byId("incident-detail");
  if (!item) return;
  target.innerHTML = (item.snapshot
    ? '<img class="evidence" src="' + esc(item.snapshot) + '" alt="لقطة الحادث مع مربع الكشف">' : "") +
    '<div class="form-content"><h3>' + esc(item.source) + '</h3><p>' + esc(item.site || labels[item.kind]) + '</p>' +
    '<div class="incident-data">' + severity(item.label) + stateBadge(item.state) +
    '<span class="state">الثقة ' + confidence(item.confidence) + '</span></div>' +
    '<p>وقت الرصد: ' + dateStamp(item.occurred_at) + '</p>' +
    (item.clip_seconds !== null ? '<p>موضع الكشف في الفيديو: ' + decimal(item.clip_seconds) + ' ثانية</p>' : "") +
    (item.acknowledged_at ? '<p>وقت الاستلام: ' + dateStamp(item.acknowledged_at) + '</p>' : "") +
    (item.resolved_at ? '<p>وقت الإغلاق: ' + dateStamp(item.resolved_at) + '</p>' : "") +
    (item.note ? '<p>ملاحظة الإغلاق: ' + esc(item.note) + '</p>' : "") +
    (item.state !== "resolved" ? '<label for="resolve-note">ملاحظة الإغلاق <textarea id="resolve-note" maxlength="500"></textarea></label>' : "") +
    '</div>' +
    (item.state !== "resolved" ? '<div class="form-footer">' +
    (item.state === "open" ? '<button type="button" class="button primary" data-action="acknowledge">استلام الإنذار</button>' : "") +
    '<button type="button" class="button secondary" data-action="resolve">إغلاق الحادث</button></div>' : "");
}
