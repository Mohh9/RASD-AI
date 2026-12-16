"""Local persistence for camera configuration, policies, and incident evidence."""

from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import json
import sqlite3

from inference.media import utc_now


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cameras (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, site TEXT NOT NULL,
                    kind TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS policy (
                    id INTEGER PRIMARY KEY CHECK (id=1), config TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, camera_id TEXT,
                    source TEXT NOT NULL, site TEXT NOT NULL, kind TEXT NOT NULL,
                    label TEXT NOT NULL, confidence REAL NOT NULL, box TEXT NOT NULL,
                    occurred_at TEXT NOT NULL, clip_seconds REAL, snapshot BLOB,
                    state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','acknowledged','resolved')),
                    acknowledged_at TEXT, resolved_at TEXT, note TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS incidents_occurred ON incidents(occurred_at DESC);
                CREATE INDEX IF NOT EXISTS incidents_state ON incidents(state);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def cameras(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM cameras ORDER BY site,name")]

    def camera(self, camera_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
            return dict(row) if row else None

    def save_camera(self, settings, camera_id=None):
        values = (settings["name"], settings["site"], settings["kind"], settings["source"])
        with self.connection() as db:
            if camera_id:
                cursor = db.execute("UPDATE cameras SET name=?,site=?,kind=?,source=? WHERE id=?",
                                    (*values, camera_id))
                if not cursor.rowcount:
                    return None
            else:
                camera_id = uuid4().hex
                db.execute("INSERT INTO cameras VALUES (?,?,?,?,?,?)", (camera_id, *values, utc_now()))
        return self.camera(camera_id)

    def delete_camera(self, camera_id):
        with self.connection() as db:
            return bool(db.execute("DELETE FROM cameras WHERE id=?", (camera_id,)).rowcount)

    def policy(self, defaults):
        with self.connection() as db:
            row = db.execute("SELECT config FROM policy WHERE id=1").fetchone()
        return defaults | (json.loads(row["config"]) if row else {})

    def save_policy(self, values):
        with self.connection() as db:
            db.execute("INSERT INTO policy VALUES (1,?) ON CONFLICT(id) DO UPDATE SET config=excluded.config",
                       (json.dumps(values),))

    def insert_incident(self, session, hit, snapshot, stamp, seconds):
        incident_id = uuid4().hex
        with self.connection() as db:
            db.execute("""
                INSERT INTO incidents (id,session_id,camera_id,source,site,kind,label,confidence,
                                       box,occurred_at,clip_seconds,snapshot)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (incident_id, session.id, session.camera_id, session.name, session.site,
                  session.kind, hit.label, hit.confidence, json.dumps(hit.xyxy), stamp, seconds, snapshot))
        return incident_id

    def list_incidents(self, state, label, limit):
        filters, values = [], []
        if state:
            filters.append("state=?")
            values.append(state)
        if label:
            filters.append("label=?")
            values.append(label)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        with self.connection() as db:
            rows = db.execute("""
                SELECT id,session_id,camera_id,source,site,kind,label,confidence,box,occurred_at,
                       clip_seconds,state,acknowledged_at,resolved_at,note,snapshot IS NOT NULL AS evidence
                FROM incidents
            """ + where + " ORDER BY occurred_at DESC, rowid DESC LIMIT ?", (*values, limit))
            result = [dict(row) for row in rows]
        for row in result:
            row["box"] = json.loads(row["box"])
            row["snapshot"] = f"/api/incidents/{row['id']}/snapshot" if row.pop("evidence") else None
        return result

    def transition(self, incident_id, action, note):
        now = utc_now()
        with self.connection() as db:
            if action == "acknowledge":
                cursor = db.execute("UPDATE incidents SET state='acknowledged',acknowledged_at=? "
                                    "WHERE id=? AND state='open'", (now, incident_id))
            else:
                cursor = db.execute("UPDATE incidents SET state='resolved',resolved_at=?,note=? "
                                    "WHERE id=? AND state!='resolved'", (now, note, incident_id))
            if cursor.rowcount:
                return True
            exists = db.execute("SELECT 1 FROM incidents WHERE id=?", (incident_id,)).fetchone()
            return False if exists else None

    def snapshot(self, incident_id):
        with self.connection() as db:
            row = db.execute("SELECT snapshot FROM incidents WHERE id=?", (incident_id,)).fetchone()
            return row["snapshot"] if row else None

    def counts(self):
        with self.connection() as db:
            return {r["state"]: r["n"] for r in db.execute(
                "SELECT state,count(*) AS n FROM incidents GROUP BY state")}
