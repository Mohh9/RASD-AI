import assert from "node:assert/strict";
import test from "node:test";
import { cameraTile } from "../frontend/cameras.mjs";
import { ExperimentLoop, ExperimentSelection } from "../frontend/experiments.mjs";

test("camera tiles only use actual frames and flag the detected class", () => {
  const item = {id: "1234567890", name: "Loading dock", kind: "rtsp", site: "Warehouse"};
  const active = new Set(["running"]);
  assert.doesNotMatch(cameraTile(item, null, active), /data-preview|camera-tile fire/);
  const session = {id: "actual-session", status: "running", frame_index: 4, detections: [{label: "fire"}]};
  assert.match(cameraTile(item, session, active), /camera-tile fire/);
  assert.match(cameraTile(item, session, active), /\/api\/sessions\/actual-session\/frame/);
  assert.match(cameraTile(item, session, active), /CAM-12345678/);
});

test("exclusions are reversible and removed from the saved playlist", () => {
  let value = null;
  const storage = {getItem: () => value, setItem: (_, saved) => { value = saved; }};
  const selection = new ExperimentSelection(storage);
  assert.deepEqual([...selection.excluded], ["jeddah-yard-smoke", "jeddah-floor-smoke"]);
  selection.setPlaylist(["b", "jeddah-yard-smoke", "a", "b"]);
  assert.deepEqual(selection.ids, ["b", "a"]);
  selection.setExcluded("b", true);
  selection.setExcluded("jeddah-yard-smoke", false);
  const reopened = new ExperimentSelection(storage);
  assert.deepEqual(reopened.ids, ["a"]);
  assert.deepEqual([...reopened.excluded], ["jeddah-floor-smoke", "b"]);
});

test("the loop waits for the current real session, wraps in order and stops its own video", async () => {
  const launched = [];
  const canceled = [];
  const loop = new ExperimentLoop({
    launch: async item => ({id: item + launched.push(item)}),
    cancel: async id => canceled.push(id),
    changed() {},
  });
  loop.start(["a", "b"]);
  await Promise.resolve();
  loop.observe({id:"a1", status:"running"});
  assert.deepEqual(launched, ["a"]);
  loop.observe({id:"a1", status:"completed"});
  await Promise.resolve();
  loop.observe({id:"b2", status:"completed"});
  await Promise.resolve();
  assert.deepEqual(launched, ["a", "b", "a"]);
  await loop.stop();
  loop.observe({id:"a3", status:"completed"});
  assert.deepEqual(canceled, ["a3"]);
  assert.deepEqual(launched, ["a", "b", "a"]);
});

test("a stop requested during upload cancels the returned session without starting another", async () => {
  const pending = Promise.withResolvers();
  const canceled = [];
  const loop = new ExperimentLoop({
    launch: () => pending.promise,
    cancel: async id => canceled.push(id),
    changed() {},
  });
  loop.start(["a", "b"]);
  await loop.stop();
  pending.resolve({id:"late-session"});
  await Promise.resolve();
  await Promise.resolve();
  assert.deepEqual(canceled, ["late-session"]);
  assert.equal(loop.run, null);
});

test("the loop stops when all selected clips fail", async () => {
  const launched = [];
  const loop = new ExperimentLoop({
    launch: async item => { launched.push(item); throw new Error("failed"); },
    changed() {},
  });
  loop.start(["a", "b"]);
  await Promise.resolve();
  await Promise.resolve();
  assert.deepEqual(launched, ["a", "b"]);
  assert.equal(loop.run, null);
  assert.match(loop.message, /failed/);
});
