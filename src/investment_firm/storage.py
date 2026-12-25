"""SQLite run/event persistence and immutable, content-addressed source snapshots."""

from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import uuid

from .models import utc_now

TERMINAL = {'completed', 'incomplete', 'failed', 'interrupted'}


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        (root / 'sources').mkdir(exist_ok=True)
        self.db = root / 'research.sqlite3'
        with self.connect() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, created TEXT NOT NULL, updated TEXT NOT NULL,
                    status TEXT NOT NULL, request TEXT NOT NULL, report TEXT, error TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                    created TEXT NOT NULL, agent TEXT NOT NULL, message TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS events_run ON events(run_id, id);
            ''')

    def connect(self):
        conn = sqlite3.connect(self.db, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA journal_mode=WAL')
        return conn

    def create(self, request: dict) -> str:
        run_id = uuid.uuid4().hex
        now = utc_now()
        with self.connect() as conn:
            conn.execute('INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)',
                         (run_id, now, now, 'queued', json.dumps(request), None, None))
        return run_id

    def update(self, run_id: str, status: str, report: dict | None = None, error: str | None = None):
        with self.connect() as conn:
            conn.execute('UPDATE runs SET status=?, updated=?, report=COALESCE(?, report), error=? WHERE id=?',
                         (status, utc_now(), json.dumps(report, allow_nan=False) if report else None, error, run_id))

    def event(self, run_id: str, agent: str, message: str, payload: dict | None = None):
        with self.connect() as conn:
            conn.execute('INSERT INTO events(run_id, created, agent, message, payload) VALUES (?, ?, ?, ?, ?)',
                         (run_id, utc_now(), agent, message, json.dumps(payload or {}, allow_nan=False)))

    def get(self, run_id: str) -> dict:
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()
            if row is None:
                raise KeyError('Research run not found.')
            result = dict(row)
            events = conn.execute('SELECT * FROM events WHERE run_id=? ORDER BY id', (run_id,)).fetchall()
        result['request'] = json.loads(result['request'])
        result['report'] = json.loads(result['report']) if result['report'] else None
        result['events'] = [dict(row) | {'payload': json.loads(row['payload'])} for row in events]
        return result

    def list(self, *, live_only: bool = False) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute("""
                SELECT id, created, updated, status, request, error,
                       json_extract(report, '$.dossier.company') AS company,
                       json_extract(report, '$.financials.latest_period') AS latest_period
                FROM runs
                WHERE NOT ? OR json_extract(request, '$.mode') = 'live'
                ORDER BY created DESC LIMIT 100
            """, (live_only,)).fetchall()
        return [dict(row) | {'request': json.loads(row['request'])} for row in rows]

    def filing_cache(self, ticker):
        """Reuse accession-specific documents only. Directory, submissions and facts stay fresh."""
        with self.connect() as conn:
            rows = conn.execute("""
                SELECT json_extract(report, '$.dossier.snapshots') AS snapshots
                FROM runs WHERE json_extract(request, '$.ticker') = ?
                    AND json_extract(request, '$.mode') = 'live' AND report IS NOT NULL
                ORDER BY created DESC LIMIT 4
            """, (ticker,)).fetchall()
        cache = {}
        for row in rows:
            for snap in json.loads(row['snapshots'] or '[]'):
                if (snap['url'].startswith('https://www.sec.gov/Archives/edgar/data/')
                        and snap.get('content_type', '').lower().startswith(('text/html', 'application/xhtml+xml'))):
                    cache.setdefault(snap['url'], snap)
        return cache

    def recover_interrupted(self):
        """Single-process local server: do not silently rerun potentially billable jobs."""
        with self.connect() as conn:
            conn.execute("UPDATE runs SET status='interrupted', error='Process stopped before completion. Start a new run.', updated=? WHERE status NOT IN ('completed','incomplete','failed','interrupted')", (utc_now(),))

    def snapshot(self, raw: bytes, url: str, content_type: str) -> dict:
        digest = sha256(raw).hexdigest()
        path = self.root / 'sources' / digest
        try:
            with path.open('xb') as handle:
                handle.write(raw)
        except FileExistsError:
            pass
        return {'sha256': digest, 'url': url, 'content_type': content_type,
                'retrieved_at': utc_now(), 'bytes': len(raw)}
