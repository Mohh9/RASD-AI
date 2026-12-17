import { byId, cameraCode, confidence, decimal, esc, errors, fullStamp, icon, labels, severity, timeStamp, toast } from "./ui.mjs?v=operations-20261217";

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

export const FALSE_ALARM_NOTE = "إنذار غير صحيح";

function reviewLabel(item) {
  if (item.state === "open") return "يحتاج تحقق";
  if (item.state === "acknowledged") return "تم استلام الإنذار";
  return falseAlarm(item) ? FALSE_ALARM_NOTE : "مغلق";
}

function falseAlarm(item) {
  return item.state === "resolved" && (item.note === FALSE_ALARM_NOTE || item.note?.startsWith(FALSE_ALARM_NOTE + "\n"));
}

function reviewChip(item) {
  return '<span class="state review-state ' + esc(item.state) +
    (falseAlarm(item) ? " false-alarm" : "") + '"><span class="status-dot"></span>' + esc(reviewLabel(item)) + '</span>';
}

export function renderIncidentRows(incidents, {table=false}={}) {
  if (!incidents.length) return '<div class="list-empty">' + icon("bell") + '<p>لا توجد إنذارات مطابقة.</p></div>';
  const heading = table ? '<div class="history-head" aria-hidden="true"><span>المصدر</span><span>الحدث</span><span>وقت الاكتشاف</span><span>حالة المراجعة</span><span></span></div>' : "";
  return heading + incidents.map(item => {
    const code = cameraCode(item.camera_id);
    return '<article class="incident-row"><div class="incident-source">' +
      (item.snapshot ? '<img loading="lazy" src="' + esc(item.snapshot) + '" alt="">' : '<span class="thumbnail-empty">' + icon("camera") + '</span>') +
      '<span><strong>' + esc(item.source) + '</strong><small>' + esc(item.site || labels[item.kind]) +
      (code ? ' <bdi class="numeric">' + esc(code) + '</bdi>' : "") + '</small></span></div>' +
      '<div class="incident-type">' + severity(item.label) + '</div>' +
      '<time class="incident-when numeric" dir="ltr" datetime="' + esc(item.occurred_at) + '">' + fullStamp(item.occurred_at) + '</time>' +
      '<div class="incident-review">' + reviewChip(item) + '</div>' +
      '<button class="button secondary incident-open" type="button" data-incident="' + esc(item.id) + '">التفاصيل' + icon("chevron") + '</button></article>';
  }).join("");
}

function metadataRow(iconName, label, value) {
  return '<div class="metadata-row"><dt>' + icon(iconName) + '<span>' + label + '</span></dt><dd>' + value + '</dd></div>';
}

function timelineItem(title, timestamp) {
  return '<li><strong>' + title + '</strong><time class="numeric" dir="ltr" datetime="' + esc(timestamp) + '">' + timeStamp(timestamp) + '</time></li>';
}

function savedNote(item) {
  if (!falseAlarm(item)) return item.note;
  return item.note.slice(FALSE_ALARM_NOTE.length).trim();
}

export function renderIncidentDetails(item, draft="") {
  const type = labels[item.label] ?? "حدث";
  const code = cameraCode(item.camera_id);
  const occurred = fullStamp(item.occurred_at);
  const note = savedNote(item);
  const snapshot = item.snapshot
    ? '<img class="evidence" src="' + esc(item.snapshot) + '" alt="لقطة الاكتشاف المسجّلة من المصدر">' +
      '<time class="media-chip media-time" dir="ltr" datetime="' + esc(item.occurred_at) + '">' + occurred + '</time>' +
      '<span class="media-chip media-source"' + (code ? ' dir="ltr"' : "") + '>' + esc(code || labels[item.kind]) + '</span>' +
      '<button class="media-expand icon-button" type="button" data-fullscreen="event-viewport" aria-label="توسيع لقطة الحدث إلى ملء الشاشة">' + icon("expand") + '</button>'
    : '<div class="screen-empty">' + icon("camera") + '<p>لا توجد لقطة محفوظة لهذا التنبيه.</p></div>';
  const sourceLabel = code
    ? '<span>' + esc(item.source) + ' <bdi class="numeric">' + esc(code) + '</bdi></span>' : esc(item.source);
  const metadata = metadataRow("building", "المنشأة", esc(item.site || "غير محددة")) +
    metadataRow("camera", code ? "الكاميرا" : "المصدر", sourceLabel) +
    metadataRow("calendar", "وقت الاكتشاف", '<time class="numeric" dir="ltr" datetime="' + esc(item.occurred_at) + '">' + occurred + '</time>') +
    metadataRow("fire", "نوع الحدث", esc(type)) +
    (item.confidence == null ? "" : metadataRow("bars", "ثقة الكشف", '<span class="state confidence-value">' + confidence(item.confidence) + '</span>')) +
    (item.clip_seconds == null ? "" : metadataRow("clock", "موضع اللقطة في الفيديو", decimal(item.clip_seconds) + " ث"));
  const timeline = timelineItem("رصد النظام وجود " + esc(type) + " وأنشأ التنبيه", item.occurred_at) +
    (item.acknowledged_at ? timelineItem("تم استلام الإنذار", item.acknowledged_at) : "") +
    (item.resolved_at ? timelineItem(falseAlarm(item) ? "أُغلق كإنذار غير صحيح" : "تم إغلاق الحادث", item.resolved_at) : "");
  const review = item.state === "resolved"
    ? '<div class="resolved-note">' + reviewChip(item) + (note ? '<p>' + esc(note) + '</p>' : '<p>لا توجد ملاحظة محفوظة.</p>') + '</div>'
    : '<div class="review-actions">' +
      (item.state === "open" ? '<button class="button review-primary" data-action="acknowledge" type="button">' + icon("check") + 'استلام الإنذار</button>' :
        '<button class="button review-primary" data-action="resolve" type="button">' + icon("check") + 'إغلاق الحادث</button>') +
      '<button class="button secondary" data-action="false-alarm" type="button">' + icon("close") + 'إنذار غير صحيح</button></div>' +
      '<label class="note-label" for="resolve-note">إضافة ملاحظة <textarea id="resolve-note" maxlength="480" rows="2" placeholder="اكتب ملاحظة تُحفظ عند الإغلاق…">' +
        esc(draft) + '</textarea></label>' +
      (item.state === "open" ? '<button class="quiet close-incident" data-action="resolve" type="button">إغلاق الحادث</button>' : "");

  return '<div class="event-upper"><div class="media-viewport event-viewport" id="event-viewport">' + snapshot + '</div>' +
    '<div class="event-information"><header class="event-alert">' + icon("alert") + '<div><h1>اشتباه بوجود ' +
    esc(type) + '</h1>' + reviewChip(item) + '</div></header><dl class="panel metadata">' + metadata + '</dl></div></div>' +
    '<div class="event-lower"><section class="panel event-timeline" aria-labelledby="timeline-title"><header class="detail-panel-head">' +
    icon("clock") + '<h2 id="timeline-title">التسلسل الزمني</h2></header><ol class="timeline">' + timeline + '</ol></section>' +
    '<section class="panel event-actions" aria-labelledby="actions-title"><header class="detail-panel-head">' + icon("list") +
    '<h2 id="actions-title">الإجراء</h2></header><div class="event-action-content">' + review + '</div></section></div>';
}
