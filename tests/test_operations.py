from types import SimpleNamespace

from backend.monitoring import EpisodeGate
from backend.store import Store
from inference.core import Detection


def test_alarm_requires_matching_frames_prioritizes_classes_and_rearms():
    smoke = Detection("smoke", .65, (10, 10, 60, 60))
    moved = Detection("smoke", .60, (200, 200, 260, 260))
    fire = Detection("fire", .72, (10, 10, 60, 60))
    gate = EpisodeGate(2, 5)
    assert gate.update([smoke], 0) == []
    assert gate.update([moved], 1) == []
    gate.interrupted()
    assert gate.update([moved], 2) == []
    assert gate.update([moved, fire], 3) == [moved]
    assert gate.update([moved, fire], 4) == [fire]
    assert gate.update([moved, fire], 5) == []
    assert gate.update([], 11) == []
    assert gate.update([smoke], 12) == []
    assert gate.update([smoke], 13) == [smoke]


def test_store_persists_camera_policy_and_incident_lifecycle(tmp_path):
    path = tmp_path / "operations.sqlite3"
    store = Store(path)
    assert not store.cameras() and not store.list_incidents(None, None, 10)
    camera = store.save_camera({"name": "Warehouse", "site": "Riyadh", "kind": "webcam", "source": "0"})
    store.save_policy({"rearm_seconds": 17})
    session = SimpleNamespace(id="session", camera_id=camera["id"], name=camera["name"],
                              site=camera["site"], kind=camera["kind"])
    sample = Detection("fire", .88, (10, 10, 40, 40))
    event = store.insert_incident(session, sample, b"jpeg-evidence", "2026-12-16T12:04:00+00:00", None)
    saved = Store(path)
    assert saved.camera(camera["id"])["site"] == "Riyadh"
    assert saved.policy({"rearm_seconds": 12})["rearm_seconds"] == 17
    assert saved.transition(event, "acknowledge", "") is True
    assert saved.transition(event, "acknowledge", "") is False
    assert saved.transition(event, "resolve", "Reviewed onsite") is True
    assert saved.delete_camera(camera["id"]) is True
    assert saved.list_incidents("resolved", "fire", 10)[0]["note"] == "Reviewed onsite"
    assert saved.snapshot(event) == b"jpeg-evidence"
