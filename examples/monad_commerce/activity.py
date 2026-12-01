"""Operator-side record of which local channel placed each order.

The channel is a display label supplied by loopback clients (the browser page
or the MCP node); it never authorizes anything. Payment authority stays in Core.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading

CHANNELS = frozenset({'web', 'mcp'})


def channel_label(value):
    return value if value in CHANNELS else 'web'


class ActivityLog:
    def __init__(self, path=None, *, limit=50):
        self.path = Path(path) if path else None
        self.limit = limit
        self.lock = threading.Lock()
        self.entries = []
        if self.path and self.path.exists():
            loaded = json.loads(self.path.read_text())
            self.entries = [{'purchase_id': str(e['purchase_id']), 'channel': channel_label(e.get('channel')),
                             'recorded_at': str(e['recorded_at'])} for e in loaded][-limit:]

    def record(self, purchase_id, channel):
        """Remember the first channel that placed an order; retries keep it."""
        with self.lock:
            if any(entry['purchase_id'] == purchase_id for entry in self.entries):
                return
            self.entries.append({'purchase_id': purchase_id, 'channel': channel_label(channel),
                                 'recorded_at': datetime.now(timezone.utc).isoformat(timespec='seconds')})
            self.entries = self.entries[-self.limit:]
            self._persist()

    def recent(self, count=10):
        with self.lock:
            return [dict(entry) for entry in reversed(self.entries[-count:])]

    def _persist(self):
        if not self.path:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix='.activity-')
        try:
            with os.fdopen(handle, 'w') as stream:
                json.dump(self.entries, stream)
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
