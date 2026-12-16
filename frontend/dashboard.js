const byId = id => document.getElementById(id);
const siteButtons = new Map();
let activeCamera = null;
let currentJob = null;
let pollTimer = null;
let displayedEvents = -1;
let busy = false;

async function api(path, options) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) {
    throw Error(typeof payload.detail === "string" ? payload.detail : "Check the source and detection settings.");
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

function selectCamera(site, camera) {
  if (busy) return;
  if (pollTimer) clearTimeout(pollTimer);
  currentJob = null;
  activeCamera = {site, camera};
  for (const [id, button] of siteButtons) button.setAttribute("aria-pressed", String(id === camera.id));
  byId("source-name").textContent = camera.name;
  byId("breadcrumb").textContent = site.city + " / " + site.name;
  byId("feed-label").textContent = camera.code + " / " + camera.view;
  byId("provenance").textContent = "Synthetic footage";
  setState("ready", "Ready");
  byId("recording").replaceChildren(...camera.clips.map(clip => option(clip.id, clip.label)));
  if (!camera.clips.length) byId("recording").add(option("", "No recordings available"));
  const preview = byId("preview");
  const stream = byId("stream");
  stream.hidden = true;
  stream.removeAttribute("src");
  preview.hidden = !camera.preview;
  if (camera.preview) preview.src = camera.preview;
  else preview.removeAttribute("src");
  byId("empty-screen").hidden = Boolean(camera.preview);
  byId("empty-screen").textContent = "No preview available for this camera.";
  byId("error").textContent = "";
  setReadings();
  displayedEvents = -1;
  renderIncidents([]);
  setBusy(false);
}

function buildDirectory(sites) {
  byId("site-count").textContent = sites.length + (sites.length === 1 ? " site" : " sites");
  for (const site of sites) {
    const group = document.createElement("section");
    group.className = "site-group";
    const city = document.createElement("h3");
    city.textContent = site.city;
    const name = document.createElement("p");
    name.className = "site-company";
    name.textContent = site.name;
    group.append(city, name);
    for (const camera of site.cameras) {
      const button = document.createElement("button");
      button.className = "camera-button";
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      for (const [value, css] of [[camera.code, "camera-code"], [camera.name, ""], [camera.view, "camera-view"]]) {
        const text = document.createElement("span");
        text.className = css;
        text.textContent = value;
        button.append(text);
      }
      button.addEventListener("click", () => selectCamera(site, camera));
      siteButtons.set(camera.id, button);
      group.append(button);
    }
    byId("sites").append(group);
  }
  if (sites[0]?.cameras.length) selectCamera(sites[0], sites[0].cameras[0]);
}

function setState(value, label) {
  byId("camera-status").className = "state " + value;
  byId("camera-state").textContent = label;
}

function setReadings(latency = null, fps = null, boxes = null) {
  byId("latency").textContent = latency === null ? "—" : latency + " ms";
  byId("fps").textContent = fps === null ? "—" : fps + " FPS";
  byId("boxes").textContent = boxes ?? "—";
}

function renderIncidents(events) {
  if (events.length === displayedEvents) return;
  displayedEvents = events.length;
  byId("incident-count").textContent = events.length + (events.length === 1 ? " incident" : " incidents");
  const holder = byId("incidents");
  holder.replaceChildren();
  if (!events.length) {
    const empty = document.createElement("p");
    empty.className = "empty-timeline";
    empty.textContent = "No confirmed incidents in this session.";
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
    img.alt = "Detection snapshot";
    link.append(img);
    const info = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = event.label;
    title.className = event.label;
    const stamp = document.createElement("time");
    stamp.dateTime = event.timestamp_utc;
    const clipTime = event.source_seconds === null ? "" : " · +" + event.source_seconds.toFixed(2) + " s in clip";
    stamp.textContent = new Date(event.timestamp_utc).toLocaleTimeString() + clipTime;
    info.append(title, stamp);
    const confidence = document.createElement("span");
    confidence.className = "confidence";
    confidence.textContent = Math.round(event.confidence * 100) + "%";
    row.append(link, info, confidence);
    holder.append(row);
  }
}

function showEngine(engine) {
  if (!engine) return;
  byId("engine-dot").classList.add("ready");
  byId("engine-status").textContent = "Local detector ready";
  byId("engine").textContent = engine;
}

function renderJob(state) {
  const running = ["starting", "running"].includes(state.status);
  setState(state.status, ({starting:"Opening",running:"Monitoring",completed:"Completed",stopped:"Stopped",error:"Source error"})[state.status]);
  byId("source-name").textContent = state.source;
  byId("breadcrumb").textContent = state.camera ? state.camera.city + " / " + state.camera.site : "External source";
  byId("feed-label").textContent = state.camera ? state.camera.code + " / " + state.camera.clip : "Monitoring session";
  byId("provenance").textContent = ({synthetic:"Synthetic footage",real:"Real-world footage",unspecified:"Provenance unspecified"})[state.footage];
  const stream = byId("stream");
  if (state.frame_index >= 0) {
    stream.hidden = false;
    byId("preview").hidden = true;
    byId("empty-screen").hidden = true;
  } else if (state.error) {
    byId("preview").hidden = true;
    byId("empty-screen").hidden = false;
    byId("empty-screen").textContent = "The source could not provide a frame.";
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
  if (!byId("confirm").reportValidity()) throw Error("Confirmation frames must be between 1 and 30.");
  return {confidence:Number(byId("confidence").value) / 100, confirm_frames:Number(byId("confirm").value)};
}

function start(kind, source) {
  return api("/api/jobs", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({kind, source, ...detectionSettings()})});
}

function refreshSource() {
  const kind = byId("kind").value;
  byId("upload-fields").hidden = kind !== "upload";
  byId("demo-fields").hidden = kind !== "demo";
  byId("camera-fields").hidden = !["webcam", "rtsp"].includes(kind);
  byId("camera-label").textContent = kind === "rtsp" ? "RTSP URL" : "Camera index";
  const camera = byId("camera-input");
  camera.type = kind === "rtsp" ? "password" : "text";
  camera.value = kind === "webcam" ? "0" : "";
  camera.placeholder = kind === "rtsp" ? "rtsp://camera-address/stream" : "0";
}

byId("kind").addEventListener("change", refreshSource);
byId("open-source").addEventListener("click", () => byId("source-dialog").showModal());
byId("open-settings").addEventListener("click", () => byId("settings-dialog").showModal());
byId("confidence").addEventListener("input", () => {
  byId("confidence-value").value = byId("confidence").value + "%";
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
      if (!file) throw Error("Choose a video file.");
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
    byId("recording").replaceChildren(option("", "Choose a site camera"));
    byId("preview").hidden = true;
    byId("empty-screen").hidden = false;
    byId("empty-screen").textContent = "Opening source…";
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

setBusy(false);
renderIncidents([]);
refreshSource();
Promise.all([api("/api/sites"), api("/api/demos"), api("/api/health")])
  .then(([sites, demos, status]) => {
    buildDirectory(sites);
    byId("demo").replaceChildren(...demos.map(item => option(item.id, item.label + " · " + item.footage)));
    byId("confidence").value = Math.round(status.defaults.confidence * 100);
    byId("confidence-value").value = byId("confidence").value + "%";
    byId("confirm").value = status.defaults.confirm_frames;
    byId("engine-status").textContent = "Local detector on standby";
    showEngine(status.engine);
  })
  .catch(error => {
    byId("engine-status").textContent = "Local service unavailable";
    byId("error").textContent = error.message;
  });
