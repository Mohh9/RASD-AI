import { cameraCode, esc, icon, labels, severity, stateBadge } from "./ui.mjs?v=operations-20261217";

export function cameraTile(item, session, active) {
  const id = esc(item.id);
  const state = session?.status ?? "idle";
  const kind = item.kind;
  const video = kind === "video";
  const detections = state === "running" ? session.detections : [];
  const alert = detections.some(hit => hit.label === "fire") ? "fire" :
    detections.some(hit => hit.label === "smoke") ? "smoke" : "";
  const hasFrame = session?.frame_index >= 0 && ["running", "completed", "stopped", "stopping"].includes(state);
  const frame = hasFrame
    ? '<img data-preview="/api/sessions/' + esc(session.id) + '/frame" alt="" hidden>'
    : "";
  const code = cameraCode(item.id);
  const details = '<div><strong>' + esc(item.name) + '</strong><small>' + esc(item.site || labels[kind]) + '</small></div>';
  const controls = active.has(state)
    ? '<button type="button" class="button secondary" data-stop="' + id + '"' + (state === "stopping" ? " disabled" : "") + '>إيقاف</button>'
    : (video ? "" : '<button type="button" class="button primary" data-start="' + id + '">تشغيل</button>' +
      '<button type="button" class="button secondary" data-edit="' + id + '">تعديل</button>' +
      '<button type="button" class="quiet" data-delete="' + id + '">إزالة</button>');
  return '<article class="panel camera-tile ' + alert + '"><header class="camera-tile-head">' + details + stateBadge(state) + '</header>' +
    '<button class="camera-frame" type="button" data-source="' + id + '" aria-label="عرض ' + esc(item.name) + '">' +
    '<span class="tile-placeholder">' + icon(video ? "monitor" : "camera") + '<span>' +
    (hasFrame ? "جارٍ تحميل الإطار…" : "لا يوجد بث متاح") + '</span></span>' + frame +
    (code ? '<bdi class="media-chip media-source numeric">' + esc(code) + '</bdi>' : "") +
    (hasFrame && state !== "running" ? '<span class="frame-context">آخر إطار</span>' : "") + '</button>' +
    '<footer class="camera-tile-foot"><div class="actions"><button type="button" class="button secondary" data-source="' +
    id + '">عرض</button>' + controls + '</div>' + (alert ? severity(alert) : "") + '</footer></article>';
}

export function refreshThumbnails(container) {
  for (const image of container.querySelectorAll("img[data-preview]")) {
    if (image.dataset.pending) continue;
    const live = !image.closest(".camera-frame").querySelector(".frame-context");
    if (!live && image.getAttribute("src") && !image.hidden) continue;
    image.dataset.pending = "1";
    image.onload = () => {
      image.hidden = false;
      delete image.dataset.pending;
    };
    image.onerror = () => { delete image.dataset.pending; };
    image.src = image.dataset.preview + "?t=" + Date.now();
  }
}
