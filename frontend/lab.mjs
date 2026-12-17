import { api, byId, esc, icon, toast } from "./ui.mjs?v=loop-20261217";

const ASSETS = "/assets/demo/";
let catalog;

export async function experimentCatalog() {
  catalog ??= api(ASSETS + "catalog.json");
  try { return await catalog; }
  catch (error) {
    catalog = null;
    throw error;
  }
}

export async function launchExperiment({camera, scene}, shouldLaunch = () => true) {
  const clip = await fetch(ASSETS + scene.file);
  if (!clip.ok) throw new Error("تعذّر تحميل مقطع الاختبار.");
  const file = await clip.blob();
  if (!shouldLaunch()) return null;
  const body = new FormData();
  body.append("file", file, "اختبار · " + camera.city + " · " + camera.camera + " · " + scene.label + ".mp4");
  return api("/api/videos", {method:"POST", data:body});
}

export class TestLab {
  constructor({selection, launch, exclude}) {
    Object.assign(this, {selection, launch, exclude});
    byId("lab-camera").addEventListener("change", () => this.render());
    byId("lab-show-removed").addEventListener("change", () => this.render());
    byId("lab-list").addEventListener("click", event => this.handleClick(event));
  }

  async open() {
    if (this.cameras) {
      this.render();
      return;
    }
    byId("lab-list").innerHTML = '<p class="panel panel-empty camera-empty">جارٍ تحميل مواد الاختبار…</p>';
    try {
      this.cameras = await experimentCatalog();
      const picker = byId("lab-camera");
      picker.replaceChildren(...this.cameras.map(item => new Option(item.city + " · " + item.camera, item.id)));
      this.render();
    } catch {
      byId("lab-list").innerHTML = '<p class="panel panel-empty camera-empty">لم تُحمّل مواد الاختبار.</p>';
    }
  }

  camera() {
    return this.cameras?.find(item => item.id === byId("lab-camera").value);
  }

  render(focusId) {
    const camera = this.camera();
    if (!camera) return;
    const showExcluded = byId("lab-show-removed").checked;
    byId("lab-list").innerHTML = camera.scenes.flatMap(scene => {
      const excluded = this.selection.excluded.has(scene.id);
      if (excluded && !showExcluded) return [];
      return '<article class="panel camera-tile lab-tile"><header class="camera-tile-head"><div><strong>' + esc(scene.label) +
        '</strong><small>' + esc(camera.facility) + '</small></div><bdi class="numeric">' + esc(camera.code) + '</bdi></header>' +
        '<button type="button" class="camera-frame" data-lab-image="' + esc(scene.id) + '" aria-label="عرض صورة ' + esc(scene.label) +
        '"><img loading="lazy" src="' + ASSETS + esc(scene.image) + '" alt=""></button>' +
        '<footer class="camera-tile-foot">' + (excluded ? '<span class="state">مستبعد</span>' :
          '<button type="button" class="button secondary" data-lab-run="' + esc(scene.id) + '">' + icon("play") + 'اختبار الكشف</button>') +
        '<button type="button" class="button secondary" data-lab-exclude="' + esc(scene.id) + '">' +
        (excluded ? 'استعادة' : 'استبعاد') + '</button></footer></article>';
    }).join("") || '<p class="panel panel-empty camera-empty">لا توجد مشاهد متاحة لهذه الكاميرا.</p>';
    if (focusId) {
      const buttons = [...byId("lab-list").querySelectorAll("[data-lab-exclude]")];
      (buttons.find(button => button.dataset.labExclude === focusId) ?? byId("lab-show-removed")).focus();
    }
  }

  async handleClick(event) {
    const button = event.target.closest("button");
    const camera = this.camera();
    const id = button?.dataset.labImage ?? button?.dataset.labRun ?? button?.dataset.labExclude;
    const scene = camera?.scenes.find(item => item.id === id);
    if (!scene) return;
    if (button.dataset.labImage) {
      byId("lab-image-title").textContent = scene.label + " · " + camera.camera;
      byId("lab-image").src = ASSETS + scene.image;
      byId("lab-image-dialog").showModal();
      return;
    }
    if (button.dataset.labExclude) {
      try {
        this.exclude(id, !this.selection.excluded.has(id));
        this.render(id);
      } catch (error) { toast(error.message, true); }
      return;
    }
    button.disabled = true;
    try { await this.launch({camera, scene}); }
    catch (error) { toast(error.message, true); }
    finally { button.disabled = false; }
  }
}
