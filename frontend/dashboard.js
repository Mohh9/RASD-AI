import { applyLanguage, dateTime, isArabic, number, percent, t } from "./i18n.mjs";

const byId = id => document.getElementById(id);
const siteButtons = new Map();
let activeCamera = null;
let currentJob = null;
let pollTimer = null;
let displayedEvents = -1;
let busy = false;
let catalog = [];
let demoCatalog = [];
let latestJob = null;
let localEngine = null;

async function api(path, options) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) {
    throw Error(typeof payload.detail === "string" ? payload.detail : t("invalid_request"));
  }
  return payload;
}

function option(value, label) {
  return new Option(label, value);
}

function setBusy(value) {
  busy = value;
  for (const button of siteButtons.values()) button.disabled = value;
  byId("start").disabled = value || !activeCamera?.camera.clips.length;
  byId("recording").disabled = value || !activeCamera?.camera.clips.length;
  byId("open-source").disabled = value;
  byId("stop").disabled = !value || !currentJob;
}

function renderCamera(site, camera, selectedClip) {
  byId("source-name").textContent = t(camera.name);
  byId("breadcrumb").textContent = t(site.city) + " / " + t(site.name);
  byId("feed-label").textContent = camera.code + " / " + t(camera.view);
  byId("provenance").textContent = t("synthetic_footage");
  setState("ready");
  byId("recording").replaceChildren(...camera.clips.map(clip => option(clip.id, t(clip.label))));
  if (camera.clips.some(clip => clip.id === selectedClip)) byId("recording").value = selectedClip;
  if (!camera.clips.length) byId("recording").add(option("", t("no_recordings")));
}

function selectCamera(site, camera) {
  if (busy) return;
  if (pollTimer) clearTimeout(pollTimer);
  currentJob = null;
  latestJob = null;
  activeCamera = {site, camera};
  for (const [id, button] of siteButtons) button.setAttribute("aria-pressed", String(id === camera.id));
  renderCamera(site, camera);
  const preview = byId("preview");
  const stream = byId("stream");
  stream.hidden = true;
  stream.removeAttribute("src");
  preview.hidden = !camera.preview;
  if (camera.preview) preview.src = camera.preview;
  else preview.removeAttribute("src");
  byId("empty-screen").hidden = Boolean(camera.preview);
  byId("empty-screen").textContent = t("no_preview");
  byId("error").textContent = "";
  setReadings();
  displayedEvents = -1;
  renderIncidents([]);
  setBusy(false);
}

function buildDirectory(sites) {
  byId("sites").replaceChildren();
  siteButtons.clear();
  byId("site-count").textContent = isArabic() ? number(sites.length) : sites.length + (sites.length === 1 ? " site" : " sites");
  for (const site of sites) {
    const group = document.createElement("section");
    group.className = "site-group";
    const city = document.createElement("h3");
    city.textContent = t(site.city);
    const name = document.createElement("p");
    name.className = "site-company";
    name.textContent = t(site.name);
    group.append(city, name);
    for (const camera of site.cameras) {
      const button = document.createElement("button");
      button.className = "camera-button";
      button.type = "button";
      button.setAttribute("aria-pressed", String(activeCamera?.camera.id === camera.id));
      if (camera.preview) {
        const thumbnail = document.createElement("img");
        thumbnail.className = "camera-thumb";
        thumbnail.src = camera.preview;
        thumbnail.alt = "";
        button.append(thumbnail);
      }
      const description = document.createElement("span");
      description.className = "camera-description";
      const title = document.createElement("strong");
      title.textContent = t(camera.name);
      const meta = document.createElement("span");
      meta.className = "camera-meta";
      const code = document.createElement("bdi");
      code.className = "camera-code";
      code.textContent = camera.code;
      meta.append(code, document.createTextNode(" · " + t(camera.view)));
      description.append(title, meta);
      button.append(description);
      button.addEventListener("click", () => selectCamera(site, camera));
      siteButtons.set(camera.id, button);
      group.append(button);
    }
    byId("sites").append(group);
  }
}

function setState(value) {
  byId("camera-status").className = "state " + value;
  byId("camera-state").textContent = t(value);
}

function setReadings(latency = null, fps = null, boxes = null) {
  byId("latency").textContent = latency === null ? "—" : number(latency, 2) + (isArabic() ? " مللي ثانية" : " ms");
  byId("fps").textContent = fps === null ? "—" : number(fps, 1) + (isArabic() ? " إطار/ث" : " FPS");
  byId("boxes").textContent = boxes === null ? "—" : number(boxes);
}

function renderIncidents(events) {
  if (events.length === displayedEvents) return;
  displayedEvents = events.length;
  byId("incident-count").textContent = isArabic()
    ? (events.length === 1 ? "حادث واحد" : events.length === 2 ? "حادثان" : number(events.length) + " حوادث")
    : events.length + (events.length === 1 ? " incident" : " incidents");
  const holder = byId("incidents");
  holder.replaceChildren();
  if (!events.length) {
    const empty = document.createElement("p");
    empty.className = "empty-timeline";
    empty.textContent = t("no_incidents");
    holder.append(empty);
    return;
  }
  for (const event of [...events].reverse()) {
    const row = document.createElement("div");
    row.className = "event";
    const link = document.createElement("a");
    link.href = event.snapshot;
    link.target = "_blank";
    link.rel = "noopener";
    const img = document.createElement("img");
    img.src = event.snapshot;
    img.alt = t("snapshot");
    link.append(img);
    const info = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = t(event.label);
    title.className = event.label;
    const stamp = document.createElement("time");
    stamp.dateTime = event.timestamp_utc;
    const clipTime = event.source_seconds === null ? ""
      : " · " + number(event.source_seconds, 2) + (isArabic() ? " ثانية من التسجيل" : " s into clip");
    stamp.textContent = dateTime(event.timestamp_utc) + clipTime;
    info.append(title, stamp);
    const confidence = document.createElement("span");
    confidence.className = "confidence";
    confidence.textContent = percent(event.confidence);
    row.append(link, info, confidence);
    holder.append(row);
  }
}

function showEngine(engine) {
  if (!engine) {
    byId("engine-status").textContent = t("standby");
    return;
  }
  localEngine = engine;
  byId("engine-dot").classList.add("ready");
  byId("engine-status").textContent = t("engine_ready");
  byId("engine").textContent = engine;
}

function renderJob(state) {
  latestJob = state;
  const running = ["starting", "running"].includes(state.status);
  setState(state.status);
  byId("source-name").textContent = t(state.source);
  byId("breadcrumb").textContent = state.camera ? t(state.camera.city) + " / " + t(state.camera.site) : t("external");
  byId("feed-label").textContent = state.camera ? state.camera.code + " / " + t(state.camera.clip) : t("live_session");
  byId("provenance").textContent = t(state.footage + "_footage");
  const stream = byId("stream");
  if (state.frame_index >= 0) {
    stream.hidden = false;
    byId("preview").hidden = true;
    byId("empty-screen").hidden = true;
  } else if (state.error) {
    byId("preview").hidden = true;
    byId("empty-screen").hidden = false;
    byId("empty-screen").textContent = t("no_frame");
  }
  showEngine(state.engine);
  setReadings(state.latency_ms, state.fps, state.frame_index < 0 ? null : state.detections.length);
  byId("error").textContent = state.error ?? "";
  renderIncidents(state.events);
  setBusy(running);
}

async function poll(job) {
  try {
    const state = await api("/api/jobs/" + job);
    if (currentJob !== job) return;
    renderJob(state);
    if (busy) pollTimer = setTimeout(() => poll(job), 400);
  } catch (error) {
    if (currentJob !== job) return;
    byId("error").textContent = error.message;
    pollTimer = setTimeout(() => poll(job), 1500);
  }
}

function begin(state) {
  if (pollTimer) clearTimeout(pollTimer);
  currentJob = state.id;
  displayedEvents = -1;
  const stream = byId("stream");
  stream.hidden = true;
  stream.src = "/api/jobs/" + currentJob + "/stream";
  renderJob(state);
  poll(currentJob);
}

function detectionSettings() {
  if (!byId("confirm").reportValidity()) throw Error(t("invalid_frames"));
  return {confidence:Number(byId("confidence").value) / 100,
    confirm_frames:Number(byId("confirm").value), detail:byId("detail").checked};
}

function start(kind, source) {
  return api("/api/jobs", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({kind, source, ...detectionSettings()})});
}

function refreshSource(reset = true) {
  const kind = byId("kind").value;
  byId("upload-fields").hidden = kind !== "upload";
  byId("demo-fields").hidden = kind !== "demo";
  byId("camera-fields").hidden = !["webcam", "rtsp"].includes(kind);
  byId("camera-label").textContent = t(kind === "rtsp" ? "rtsp_url" : "camera_index");
  const camera = byId("camera-input");
  camera.type = kind === "rtsp" ? "password" : "text";
  if (reset) camera.value = kind === "webcam" ? "0" : "";
  camera.placeholder = kind === "rtsp" ? "rtsp://camera-address/stream" : "0";
}

byId("kind").addEventListener("change", refreshSource);
byId("open-source").addEventListener("click", () => byId("source-dialog").showModal());
byId("open-settings").addEventListener("click", () => byId("settings-dialog").showModal());
byId("confidence").addEventListener("input", () => {
  byId("confidence-value").value = percent(Number(byId("confidence").value) / 100);
});

byId("start").addEventListener("click", async () => {
  if (busy) return;
  setBusy(true);
  try { begin(await start("location", byId("recording").value)); }
  catch (error) { byId("error").textContent = error.message; setBusy(false); }
});

byId("source-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  const button = byId("source-submit");
  button.disabled = true;
  setBusy(true);
  byId("source-error").textContent = "";
  try {
    const kind = byId("kind").value;
    let state;
    if (kind === "upload") {
      const file = byId("file").files[0];
      if (!file) throw Error(t("choose_file"));
      const form = new FormData();
      form.append("file", file);
      form.append("footage", byId("footage").value);
      for (const [key, value] of Object.entries(detectionSettings())) form.append(key, value);
      state = await api("/api/upload", {method:"POST", body:form});
    } else {
      state = await start(kind, kind === "demo" ? byId("demo").value : byId("camera-input").value);
    }
    for (const camera of siteButtons.values()) camera.setAttribute("aria-pressed", "false");
    activeCamera = null;
    byId("recording").replaceChildren(option("", t("choose_camera")));
    byId("preview").hidden = true;
    byId("empty-screen").hidden = false;
    byId("empty-screen").textContent = t("opening");
    byId("source-dialog").close();
    begin(state);
  } catch (error) {
    byId("source-error").textContent = error.message;
    setBusy(false);
  } finally { button.disabled = false; }
});

byId("stop").addEventListener("click", async () => {
  try { await api("/api/jobs/" + currentJob + "/stop", {method:"POST"}); }
  catch (error) { byId("error").textContent = error.message; }
});

function renderDemos() {
  const select = byId("demo");
  const selected = select.value;
  select.replaceChildren(...demoCatalog.map(item => option(item.id, t(item.label) + " · " + t(item.footage))));
  if (demoCatalog.some(item => item.id === selected)) select.value = selected;
}

byId("language").addEventListener("click", () => {
  applyLanguage(true);
  buildDirectory(catalog);
  renderDemos();
  refreshSource(false);
  displayedEvents = -1;
  if (activeCamera) renderCamera(activeCamera.site, activeCamera.camera, byId("recording").value);
  if (latestJob) renderJob(latestJob);
  else {
    byId("empty-screen").textContent = t("no_preview");
    renderIncidents([]);
  }
  if (!activeCamera) byId("recording").replaceChildren(option("", t("choose_camera")));
  showEngine(localEngine);
  setBusy(busy);
  byId("confidence-value").value = percent(Number(byId("confidence").value) / 100);
});

applyLanguage();
setBusy(false);
renderIncidents([]);
refreshSource();
Promise.all([api("/api/sites"), api("/api/demos"), api("/api/health")])
  .then(([sites, demos, status]) => {
    catalog = sites;
    demoCatalog = demos;
    buildDirectory(sites);
    renderDemos();
    if (sites[0]?.cameras.length) selectCamera(sites[0], sites[0].cameras[0]);
    byId("confidence").value = Math.round(status.defaults.confidence * 100);
    byId("confidence-value").value = percent(status.defaults.confidence);
    byId("confirm").value = status.defaults.confirm_frames;
    byId("detail").checked = status.defaults.detail;
    showEngine(status.engine);
  })
  .catch(error => {
    byId("engine-status").textContent = t("unavailable");
    byId("error").textContent = error.message;
  });
