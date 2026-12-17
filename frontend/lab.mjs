import { api, byId, esc, icon, toast } from "./ui.mjs?v=operations-20261217";

const ASSETS = "/assets/demo/";
let cameras;
let loading;

export class TestLab {
  constructor(acceptVideoSession) {
    this.acceptVideoSession = acceptVideoSession;
    byId("lab-camera").addEventListener("change", () => this.render());
    byId("lab-list").addEventListener("click", event => this.handleClick(event));
  }

  async open() {
    if (cameras) return;
    byId("lab-list").innerHTML = '<p class="panel panel-empty camera-empty">جارٍ تحميل مواد الاختبار…</p>';
    try {
      loading ??= api(ASSETS + "catalog.json");
      cameras = await loading;
      const picker = byId("lab-camera");
      picker.replaceChildren(...cameras.map(item => new Option(item.city + " · " + item.camera, item.id)));
      this.render();
    } catch {
      byId("lab-list").innerHTML = '<p class="panel panel-empty camera-empty">لم تُحمّل مواد الاختبار.</p>';
    } finally { loading = null; }
  }

  camera() {
    return cameras?.find(item => item.id === byId("lab-camera").value);
  }

  render() {
    const camera = this.camera();
    if (!camera) return;
    byId("lab-list").innerHTML = camera.scenes.map(scene =>
      '<article class="panel camera-tile lab-tile"><header class="camera-tile-head"><div><strong>' + esc(scene.label) +
      '</strong><small>' + esc(camera.facility) + '</small></div><bdi class="numeric">' + esc(camera.code) + '</bdi></header>' +
      '<button type="button" class="camera-frame" data-lab-image="' + esc(scene.id) + '" aria-label="عرض صورة ' + esc(scene.label) +
      '"><img loading="lazy" src="' + ASSETS + esc(scene.image) + '" alt=""></button>' +
      '<footer class="camera-tile-foot"><button type="button" class="button secondary" data-lab-run="' + esc(scene.id) + '">' +
      icon("play") + 'اختبار الكشف</button></footer></article>'
    ).join("");
  }

  async handleClick(event) {
    const button = event.target.closest("button");
    const camera = this.camera();
    const scene = camera?.scenes.find(item => item.id === (button?.dataset.labImage ?? button?.dataset.labRun));
    if (!scene) return;
    if (button.dataset.labImage) {
      byId("lab-image-title").textContent = scene.label + " · " + camera.camera;
      byId("lab-image").src = ASSETS + scene.image;
      byId("lab-image-dialog").showModal();
      return;
    }
    button.disabled = true;
    try {
      const clip = await fetch(ASSETS + scene.file);
      if (!clip.ok) throw new Error("تعذّر تحميل مقطع الاختبار.");
      const body = new FormData();
      body.append("file", await clip.blob(), "اختبار · " + camera.city + " · " + camera.camera + " · " + scene.label + ".mp4");
      const session = await api("/api/videos", {method:"POST", data:body});
      this.acceptVideoSession(session);
    } catch (error) {
      toast(error.message, true);
    } finally { button.disabled = false; }
  }
}
