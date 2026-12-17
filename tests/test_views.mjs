import assert from "node:assert/strict";
import test from "node:test";
import { FALSE_ALARM_NOTE, renderIncidentDetails } from "../frontend/alarms.mjs";
import { cameraTile } from "../frontend/cameras.mjs";

const event = {
  source: "Upload <example>.mp4", kind: "video", label: "smoke", state: "open",
  occurred_at: "2026-12-17T10:00:00Z", clip_seconds: 2.8, confidence: 0.31,
  snapshot: "/api/incidents/example/snapshot", camera_id: null, site: "",
  acknowledged_at: null, resolved_at: null, note: "",
};

test("details show real evidence and omit unsupported risk or camera values", () => {
  const html = renderIncidentDetails(event);
  assert.match(html, /اشتباه بوجود دخان/);
  assert.match(html, /يحتاج تحقق/);
  assert.match(html, /\/api\/incidents\/example\/snapshot/);
  assert.match(html, /Upload &lt;example&gt;/);
  assert.match(html, /data-action="acknowledge"/);
  assert.match(html, /data-action="false-alarm"/);
  assert.doesNotMatch(html, /CAM-|مستوى الخطورة|تم استلام الإنذار/);
});

test("resolved false alarm retains the operator note and recorded timestamps", () => {
  const html = renderIncidentDetails({
    ...event, state: "resolved", acknowledged_at: "2026-12-17T10:01:00Z",
    resolved_at: "2026-12-17T10:02:00Z", note: FALSE_ALARM_NOTE + "\nOperator <reviewed>",
  });
  assert.match(html, /أُغلق كإنذار غير صحيح/);
  assert.match(html, /تم استلام الإنذار/);
  assert.match(html, /Operator &lt;reviewed&gt;/);
  assert.doesNotMatch(html, /data-action=/);
});

test("camera tiles only use actual frames and flag the detected class", () => {
  const item = {id: "1234567890", name: "Loading dock", kind: "rtsp", site: "Warehouse"};
  const active = new Set(["running"]);
  assert.doesNotMatch(cameraTile(item, null, active), /data-preview|camera-tile fire/);
  const session = {id: "actual-session", status: "running", frame_index: 4, detections: [{label: "fire"}]};
  assert.match(cameraTile(item, session, active), /camera-tile fire/);
  assert.match(cameraTile(item, session, active), /\/api\/sessions\/actual-session\/frame/);
  assert.match(cameraTile(item, session, active), /CAM-12345678/);
});
