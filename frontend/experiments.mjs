const STORAGE_KEY = "rasd.test-scenes.v1";
const DEFAULT_EXCLUDED = ["jeddah-yard-smoke", "jeddah-floor-smoke"];

export class ExperimentSelection {
  constructor(storage) {
    this.storage = storage;
    let saved;
    try { saved = JSON.parse(storage.getItem(STORAGE_KEY) ?? "null"); }
    catch { saved = null; }
    this.excluded = new Set(Array.isArray(saved?.excluded) ? saved.excluded : DEFAULT_EXCLUDED);
    this.ids = Array.isArray(saved?.ids) ? [...new Set(saved.ids)].filter(id => !this.excluded.has(id)) : [];
  }

  setExcluded(id, excluded) {
    if (excluded) {
      this.excluded.add(id);
      this.ids = this.ids.filter(item => item !== id);
    } else {
      this.excluded.delete(id);
    }
    this.save();
  }

  setPlaylist(ids) {
    this.ids = [...new Set(ids)].filter(id => !this.excluded.has(id));
    this.save();
  }

  save() {
    this.storage.setItem(STORAGE_KEY, JSON.stringify({excluded:[...this.excluded], ids:this.ids}));
  }
}

export class ExperimentLoop {
  constructor({launch, cancel, changed}) {
    Object.assign(this, {launch, cancel, changed});
    this.run = null;
    this.message = "";
  }

  get current() { return this.run?.items[this.run.index]; }

  start(items) {
    if (this.run || !items.length) return;
    this.run = {items:[...items], index:0, failures:0, sessionId:null, stopping:false};
    this.next(this.run);
  }

  async next(run) {
    run.sessionId = null;
    this.message = "جارٍ إعداد المقطع…";
    this.changed();
    try {
      const session = await this.launch(this.current, () => !run.stopping);
      if (run.stopping) {
        if (session) await this.cancel(session.id);
        this.finish("توقفت الحلقة.");
      } else {
        run.sessionId = session.id;
        this.message = "الحلقة قيد التشغيل";
        this.changed();
      }
    } catch (error) {
      if (run.stopping) this.finish("توقفت الحلقة. " + error.message);
      else this.advance(run, error.message);
    }
  }

  observe(session) {
    const run = this.run;
    if (!run?.sessionId || run.stopping) return;
    if (session?.id !== run.sessionId) this.finish("توقفت الحلقة بعد تغيير مصدر الفيديو.");
    else if (session.status === "completed") this.advance(run);
    else if (session.status === "error") this.advance(run, "تعذّر تحليل المقطع.");
    else if (session.status === "stopped" || session.status === "stopping") this.finish("توقفت الحلقة.");
  }

  advance(run, error) {
    run.failures = error ? run.failures + 1 : 0;
    if (run.failures >= run.items.length) {
      this.finish("توقفت الحلقة. " + error);
      return;
    }
    run.index = (run.index + 1) % run.items.length;
    this.next(run);
  }

  async stop() {
    const run = this.run;
    if (!run || run.stopping) return;
    run.stopping = true;
    this.message = "جارٍ إيقاف الحلقة…";
    this.changed();
    if (!run.sessionId) return;
    try {
      await this.cancel(run.sessionId);
      this.finish("توقفت الحلقة.");
    } catch (error) {
      this.finish("توقفت الحلقة. " + error.message);
    }
  }

  finish(message) {
    this.run = null;
    this.message = message;
    this.changed();
  }
}
