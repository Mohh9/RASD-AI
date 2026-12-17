import { api, byId, cameraCode, clock, confidence, decimal, errors, esc, hydrateIcons, icon, integer,
  labels, stateBadge, toast, withSubmit } from "./ui.mjs?v=operations-20261217";
import { AlarmSound, FALSE_ALARM_NOTE, renderIncidentDetails, renderIncidentRows } from "./alarms.mjs?v=operations-20261217";
import { cameraTile, refreshThumbnails } from "./cameras.mjs?v=operations-20261217";
import { TestLab } from "./lab.mjs?v=operations-20261217";

const active = new Set(["starting", "running", "reconnecting", "stopping"]);
const pages = {monitor:"المراقبة", cameras:"الكاميرات", incidents:"سجل الإنذارات",
  settings:"إعدادات الكشف", incident:"تفاصيل التنبيه", lab:"مختبر الاختبار"};
const sound = new AlarmSound();
const lab = new TestLab(openVideoSession);
let data = {cameras:[], sessions:{}, incident_counts:{}, detector:{}};
let incidents = [];
let selected = null;
let currentPage = "monitor";
let incidentId = null;
let historyLoaded = false;
let incidentSignature = "";
let theater = null;
let pendingRemoval = null;
let policyLoaded = false;
let lastFeed = "";
let refreshInFlight = false;
let disposed = false;
const signatures = new Map();

function update(id, markup) {
  if (signatures.get(id) !== markup) {
    const target = byId(id);
    const focused = target.contains(document.activeElement) ? document.activeElement?.dataset : null;
    target.innerHTML = markup;
    if (focused) {
      const match = [...target.querySelectorAll("button")].find(button =>
        Object.keys(focused).length && Object.entries(focused).every(([key, value]) => button.dataset[key] === value));
      match?.focus({preventScroll:true});
    }
    signatures.set(id, markup);
  }
}

function showPage(id) {
  if (!Object.hasOwn(pages, id)) return;
  if (currentPage !== id) closeTheater();
  currentPage = id;
  document.body.dataset.page = id;
  for (const name of Object.keys(pages)) byId("view-" + name).hidden = name !== id;
  const navigationPage = id === "incident" ? "incidents" : id;
  for (const button of document.querySelectorAll(".nav-item")) {
    button.classList.toggle("current", button.dataset.view === navigationPage);
    if (button.dataset.view === navigationPage) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  byId("page-crumb").textContent = pages[id];
  renderFeed();
  if (id === "incident") renderOpenIncident();
  if (id === "lab") lab.open();
  window.scrollTo({top:0});
}

function syncPage() {
  const route = location.hash.slice(1);
  const match = /^incident\/([a-f0-9]{32})$/.exec(route);
  incidentId = match?.[1] ?? null;
  showPage(incidentId ? "incident" : (route && route !== "incident" && Object.hasOwn(pages, route) ? route : "monitor"));
}

function navigate(route) {
  if (location.hash.slice(1) !== route) history.pushState(null, "", "#" + route);
  syncPage();
}

function camera(id) {
  return data.cameras.find(item => item.id === id);
}

function stateFor(id) {
  return data.sessions[id]?.status ?? "idle";
}

function renderHeader() {
  const detector = data.detector;
  byId("engine-dot").className = "status-dot " + (detector.state ?? "");
  byId("engine-label").textContent = ({
    standby:"الكاشف المحلي بانتظار مصدر", ready:"الكاشف المحلي جاهز", missing:"نموذج الكشف غير متاح",
  })[detector.state] ?? "جارٍ التحقق من النظام";
  byId("engine-name").textContent = detector.model ?? "RASD";
  const count = data.incident_counts.open ?? 0;
  byId("metric-cameras").textContent = integer(data.cameras.length);
  byId("metric-live").textContent = integer(Object.values(data.sessions).filter(item => item.status === "running" && item.camera_id).length);
  byId("metric-alerts").textContent = integer(count);
  byId("metric-alerts").parentElement.classList.toggle("is-active", count > 0);
  byId("nav-count").textContent = integer(count);
  byId("nav-count").hidden = count === 0;
  byId("notification-dot").hidden = count === 0;
  byId("notifications").setAttribute("aria-label", count ? "سجل الإنذارات، " + integer(count) + " بانتظار المراجعة" : "سجل الإنذارات");
  const open = incidents.filter(item => item.state === "open");
  const newest = open.find(item => item.label === "fire") ?? open[0];
  const banner = byId("global-alert");
  banner.hidden = !count;
  banner.classList.toggle("fire", newest?.label === "fire");
  byId("global-message").textContent = newest
    ? labels[newest.label] + " · " + newest.source + " · إنذارات بانتظار المراجعة: " + integer(count)
    : "إنذارات بانتظار المراجعة: " + integer(count);
}

function renderCameras() {
  const video = data.sessions.video;
  const sources = [...data.cameras];
  if (video) sources.unshift({id:"video",name:video.name,site:"تحليل فيديو",kind:"video"});
  update("source-list", sources.map(item =>
    '<button type="button" class="source-button" data-source="' + esc(item.id) + '" aria-pressed="' +
    (selected === item.id) + '"><span>' + icon(item.kind === "video" ? "monitor" : "camera") +
    '</span><span class="source-copy"><strong>' + esc(item.name) + '</strong><small>' + esc(item.site) +
    (cameraCode(item.id) ? ' · <bdi class="numeric">' + esc(cameraCode(item.id)) + '</bdi>' : "") +
    '</small></span>' + stateBadge(stateFor(item.id)) + '</button>'
  ).join("") || '<p class="panel-empty">لم تضف أي كاميرا بعد.</p>');

  update("camera-list", sources.map(item => cameraTile(item, data.sessions[item.id], active)).join("") ||
    '<div class="panel list-empty camera-empty">' + icon("camera") + '<p>لم تضف أي مصدر بعد.</p>' +
    '<button class="button secondary open-camera" type="button">إضافة كاميرا</button></div>');
  if (currentPage === "cameras") refreshThumbnails(byId("camera-list"));
}

function renderFeed() {
  const video = selected === "video";
  const item = video ? data.sessions.video : camera(selected);
  const run = data.sessions[selected];
  const state = run?.status ?? "idle";
  const label = run?.error ? (errors[run.error] ?? errors.processing_error) : null;
  const hasFrame = run?.frame_index >= 0 && ["running", "completed", "stopped", "stopping"].includes(state);
  const player = byId("stream");
  const show = currentPage === "monitor" && hasFrame;
  const mode = state === "running" || state === "stopping" ? "stream" : "frame";
  const feed = show ? "/api/sessions/" + run.id + "/" + mode : "";
  if (feed !== lastFeed) {
    lastFeed = feed;
    if (feed) player.src = feed;
    else player.removeAttribute("src");
  }
  player.hidden = !show;
  byId("empty-screen").hidden = show;
  byId("empty-upload").hidden = Boolean(item);
  byId("feed-fullscreen").hidden = !show;
  const cameraId = cameraCode(item?.id);
  byId("feed-camera-id").textContent = cameraId;
  byId("feed-camera-id").hidden = !show || !cameraId;
  byId("feed-title").textContent = item?.name ?? "شاشة المراقبة";
  byId("feed-subtitle").textContent = item ? (item.site || "فيديو مرفوع") : "اختر مصدراً للعرض";
  byId("empty-title").textContent = !item ? "لا يوجد مصدر محدد" : labels[state];
  byId("empty-note").textContent = label ?? (!item ? "أضف كاميرا أو ارفع فيديو لبدء الكشف."
    : state === "idle" ? "شغّل الكاميرا لعرض البث وبدء الرصد." : "تظهر الإطارات عند توفر المصدر.");
  byId("feed-state").textContent = item ? labels[state] : "بانتظار مصدر";
  byId("feed-state").className = "state " + state;
  byId("feed-latency").textContent = run?.latency_ms == null ? "—" : decimal(run.latency_ms) + " مللي ثانية";
  byId("feed-fps").textContent = run?.fps == null ? "—" : decimal(run.fps);
  const control = byId("feed-control");
  const running = active.has(state);
  control.hidden = !item || (video && !running);
  control.textContent = running ? "إيقاف" : "تشغيل البث";
  control.disabled = state === "stopping";
  byId("progress").hidden = !(video && run?.duration_seconds > 0);
  if (video && run?.duration_seconds > 0) {
    byId("video-progress").max = run.duration_seconds;
    byId("video-progress").value = state === "completed" ? run.duration_seconds : (run.position_seconds ?? 0);
    byId("video-position").textContent = decimal(byId("video-progress").value) + " / " + decimal(run.duration_seconds) + " ث";
  }
  const hits = state === "running" ? (run?.detections ?? []).slice(0, 10) : [];
  const fire = hits.some(hit => hit.label === "fire");
  const detectorStatus = byId("feed-detection");
  detectorStatus.textContent = fire ? "حريق مرصود" : hits.length ? "دخان مرصود" :
    (state === "running" ? "لا رصد حالياً" : "—");
  detectorStatus.className = fire ? "signal-critical" : hits.length ? "signal-warning" : "";
  byId("detections").hidden = !hits.length;
  update("detections", hits.map(hit => '<span class="severity ' + esc(hit.label) + '">' +
    (labels[hit.label] ?? "كشف") + ' ' + confidence(hit.confidence) + '</span>').join(""));
}

function filterIncidents() {
  const state = byId("state-filter").value;
  const label = byId("label-filter").value;
  const filtered = incidents.filter(item => (!state || item.state === state) && (!label || item.label === label));
  update("incident-list", renderIncidentRows(filtered, {table:true}));
}

function render() {
  if (selected && selected !== "video" && !camera(selected)) selected = null;
  renderHeader();
  renderCameras();
  renderFeed();
  update("recent-list", renderIncidentRows(incidents.slice(0, 4)));
  filterIncidents();
  if (currentPage === "incident") renderOpenIncident();
}

async function refresh(force=false) {
  if (disposed) return;
  if (refreshInFlight) {
    if (force) setTimeout(() => refresh(true), 120);
    return;
  }
  refreshInFlight = true;
  try {
    const [operations, history] = await Promise.all([api("/api/operations"), api("/api/incidents?limit=200")]);
    data = operations;
    incidents = history;
    historyLoaded = true;
    sound.observe(history);
    if (!policyLoaded) {
      const settings = operations.settings;
      byId("smoke-confidence").value = Math.round(settings.smoke_confidence * 100);
      byId("fire-confidence").value = Math.round(settings.fire_confidence * 100);
      byId("confirm-frames").value = settings.confirm_frames;
      byId("rearm-seconds").value = settings.rearm_seconds;
      byId("detail").checked = settings.detail;
      policyLoaded = true;
    }
    render();
  } catch {
    byId("engine-label").textContent = errors.unavailable;
    byId("engine-dot").className = "status-dot missing";
  } finally { refreshInFlight = false; }
}

function selectSource(id) {
  selected = id;
  navigate("monitor");
  render();
}

function openVideoSession(session) {
  data.sessions.video = session;
  selectSource("video");
  refresh(true);
}

function updateSourceField(reset) {
  const webcam = byId("camera-kind").value === "webcam";
  const field = byId("camera-source");
  byId("camera-source-label").textContent = webcam ? "رقم الكاميرا" : "عنوان البث";
  field.placeholder = webcam ? "0" : "rtsp://camera-address/stream";
  field.inputMode = webcam ? "numeric" : "url";
  if (reset) field.value = webcam ? "0" : "";
  byId("camera-hint").textContent = webcam ? "الرقم ٠ هو مدخل الكاميرا الافتراضي." :
    "أدخل عنوان البث الأساسي. يمكنك إدخال اسم المستخدم وكلمة المرور عند التشغيل.";
}

function openCamera(item=null) {
  byId("camera-form").reset();
  byId("camera-id").value = item?.id ?? "";
  byId("camera-name").value = item?.name ?? "";
  byId("camera-site").value = item?.site ?? "";
  byId("camera-kind").value = item?.kind ?? "rtsp";
  byId("camera-source").value = item?.source ?? "";
  byId("camera-dialog-title").textContent = item ? "تعديل الكاميرا" : "إضافة كاميرا";
  byId("camera-error").textContent = "";
  updateSourceField(false);
  byId("camera-dialog").showModal();
}

async function startCamera(id, credentials={}) {
  const session = await api("/api/cameras/" + id + "/start", {method:"POST", data:credentials});
  data.sessions[id] = session;
  selectSource(id);
  refresh(true);
}

function requestStart(id) {
  const item = camera(id);
  if (!item) return;
  if (item.kind === "webcam") { startCamera(id).catch(error => toast(error.message,true)); return; }
  byId("connect-form").reset();
  byId("connect-id").value = id;
  byId("connect-name").textContent = item.name + " · " + item.site;
  byId("connect-error").textContent = "";
  byId("connect-dialog").showModal();
}

async function stopSource(id) {
  const session = data.sessions[id];
  if (!session) return;
  try {
    const updated = await api("/api/sessions/" + session.id + "/stop", {method:"POST"});
    data.sessions[id] = updated;
    render();
    refresh(true);
  } catch (error) { toast(error.message, true); }
}

function showIncident(id) {
  if (incidents.some(item => item.id === id)) {
    navigate("incident/" + id);
    byId("view-incident").querySelector("h1")?.focus({preventScroll:true});
  }
}

function renderOpenIncident() {
  const item = incidents.find(entry => entry.id === incidentId);
  const signature = JSON.stringify([incidentId, item, historyLoaded]);
  if (signature === incidentSignature) return;
  const target = byId("incident-detail");
  const draft = target.dataset.incidentId === incidentId ? byId("resolve-note")?.value : "";
  target.dataset.incidentId = incidentId ?? "";
  target.innerHTML = item ? renderIncidentDetails(item, draft) :
    '<div class="panel list-empty"><p>' + (historyLoaded ? "تعذّر العثور على هذا الإنذار." : "جارٍ تحميل بيانات التنبيه…") +
    '</p><button type="button" class="button secondary" data-view="incidents">العودة إلى سجل الإنذارات</button></div>';
  target.querySelector("h1")?.setAttribute("tabindex", "-1");
  incidentSignature = signature;
}

function closeTheater() {
  if (!theater) return;
  theater.classList.remove("theater");
  theater = null;
  syncFullscreenButtons();
}

function syncFullscreenButtons() {
  for (const button of document.querySelectorAll("[data-fullscreen]")) {
    const expanded = (document.fullscreenElement || theater)?.id === button.dataset.fullscreen;
    button.innerHTML = icon(expanded ? "collapse" : "expand");
    button.setAttribute("aria-label", expanded ? "إنهاء ملء الشاشة" : "توسيع إلى ملء الشاشة");
  }
}

async function fullscreen(id) {
  const target = byId(id);
  if (!target) return;
  if (document.fullscreenElement) {
    await document.exitFullscreen();
    return;
  }
  if (theater) { closeTheater(); return; }
  try { await target.requestFullscreen(); }
  catch {
    theater = target;
    target.classList.add("theater");
    syncFullscreenButtons();
  }
}

document.addEventListener("click", event => {
  const target = event.target.closest("button");
  if (!target) return;
  const {view, source, start, stop, edit, close, incident, action} = target.dataset;
  if (view) navigate(view);
  else if (target.dataset.fullscreen) fullscreen(target.dataset.fullscreen).catch(error => toast(error.message, true));
  else if (source) selectSource(source);
  else if (start) requestStart(start);
  else if (stop) stopSource(stop);
  else if (edit) { const item = camera(edit); if (item) openCamera(item); }
  else if ("delete" in target.dataset) {
    pendingRemoval = camera(target.dataset.delete);
    if (!pendingRemoval) return;
    byId("delete-name").textContent = "هل تريد إزالة «" + pendingRemoval.name + "» من النظام؟";
    byId("delete-dialog").showModal();
  } else if (close) byId(close).close();
  else if (incident) showIncident(incident);
  else if (action && incidentId) {
    const buttons = [...byId("incident-detail").querySelectorAll("[data-action]")];
    buttons.forEach(button => { button.disabled = true; });
    const note = byId("resolve-note")?.value.trim() ?? "";
    const isFalseAlarm = action === "false-alarm";
    const endpoint = isFalseAlarm ? "resolve" : action;
    const id = incidentId;
    api("/api/incidents/" + id + "/" + endpoint, {
      method:"POST", data:{note:isFalseAlarm ? [FALSE_ALARM_NOTE, note].filter(Boolean).join("\n") : note},
    }).then(async () => {
      await refresh(true);
      toast(isFalseAlarm ? "أُغلق التنبيه كإنذار غير صحيح." :
        endpoint === "resolve" ? "أُغلق الحادث." : "تم استلام الإنذار.");
    }).catch(error => toast(error.message,true)).finally(() => { buttons.forEach(button => { button.disabled = false; }); });
  } else if (target.classList.contains("open-camera")) openCamera();
  else if (target.classList.contains("open-upload")) {
    byId("upload-form").reset();
    byId("upload-error").textContent = "";
    byId("upload-dialog").showModal();
  }
});

byId("camera-kind").addEventListener("change", () => updateSourceField(true));
byId("camera-form").addEventListener("submit", event => {
  event.preventDefault();
  withSubmit(event.currentTarget, async () => {
    const id = byId("camera-id").value;
    const item = await api("/api/cameras" + (id ? "/" + id : ""), {method:id ? "PUT" : "POST", data:{
      name:byId("camera-name").value.trim(), site:byId("camera-site").value.trim(),
      kind:byId("camera-kind").value, source:byId("camera-source").value.trim(),
    }});
    data.cameras = [...data.cameras.filter(camera => camera.id !== item.id), item];
    if (!selected) selected = item.id;
    byId("camera-dialog").close();
    render();
    refresh(true);
    toast("حُفظت الكاميرا.");
  }, "camera-error");
});
byId("connect-dialog").addEventListener("close", () => byId("connect-form").reset());
byId("connect-form").addEventListener("submit", event => {
  event.preventDefault();
  withSubmit(event.currentTarget, async () => {
    await startCamera(byId("connect-id").value, {username:byId("username").value, password:byId("password").value});
    byId("connect-dialog").close();
  }, "connect-error");
});
byId("upload-form").addEventListener("submit", event => {
  event.preventDefault();
  withSubmit(event.currentTarget, async () => {
    const file = byId("video-file").files[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    const session = await api("/api/videos", {method:"POST",data:body});
    byId("upload-dialog").close();
    openVideoSession(session);
  }, "upload-error");
});
byId("policy-form").addEventListener("submit", event => {
  event.preventDefault();
  withSubmit(event.currentTarget, async () => {
    await api("/api/policy",{method:"PUT",data:{
      smoke_confidence:Number(byId("smoke-confidence").value)/100,
      fire_confidence:Number(byId("fire-confidence").value)/100,
      confirm_frames:Number(byId("confirm-frames").value),
      rearm_seconds:Number(byId("rearm-seconds").value),detail:byId("detail").checked,
    }});
    toast("حُفظت سياسة الإنذار.");
  });
});
byId("confirm-delete").addEventListener("click", async event => {
  const target = event.currentTarget;
  const item = pendingRemoval;
  if (!item) return;
  target.disabled = true;
  try {
    await api("/api/cameras/" + item.id,{method:"DELETE"});
    data.cameras = data.cameras.filter(value => value.id !== item.id);
    byId("delete-dialog").close();
    render();
    refresh(true);
  } catch (error) { toast(error.message,true); }
  finally { target.disabled = false; }
});
byId("feed-control").addEventListener("click", () => {
  if (!selected) return;
  if (active.has(stateFor(selected))) stopSource(selected);
  else if (selected !== "video") requestStart(selected);
});
byId("state-filter").addEventListener("change", filterIncidents);
byId("label-filter").addEventListener("change", filterIncidents);
byId("sound").addEventListener("click", () => sound.toggle());
addEventListener("popstate", syncPage);
addEventListener("hashchange", syncPage);
document.addEventListener("fullscreenchange", syncFullscreenButtons);
document.addEventListener("keydown", event => { if (event.key === "Escape") closeTheater(); });
hydrateIcons();
syncPage();
byId("clock").textContent = clock();
const clockTimer = setInterval(() => { byId("clock").textContent = clock(); }, 15000);
const pollTimer = setInterval(refresh, 950);
addEventListener("pagehide", event => {
  if (event.persisted) return;
  disposed = true;
  clearInterval(clockTimer);
  clearInterval(pollTimer);
});
refresh();
