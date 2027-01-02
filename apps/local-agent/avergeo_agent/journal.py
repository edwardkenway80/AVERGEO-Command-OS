from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from avergeo_agent.secret_protection import SecretProtector


class ExecutionJournal:
    """Durable at-most-once execution journal; lease tokens are DPAPI-protected."""

    def __init__(self, path: Path, protector: SecretProtector):
        self.path = Path(path)
        self.protector = protector
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS executions (
                    job_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    result_json TEXT,
                    protected_lease BLOB,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def reserve(self, job_id: str, lease_token: str) -> tuple[str, dict[str, Any] | None]:
        """Return execute only once. A crash after reservation becomes a failed receipt."""
        with self._connect() as db:
            row = db.execute("SELECT state,result_json FROM executions WHERE job_id=?", (job_id,)).fetchone()
            protected = self.protector.protect(lease_token.encode("utf-8"))
            if row is None:
                db.execute("INSERT INTO executions(job_id,state,protected_lease) VALUES(?,?,?)",
                           (job_id, "started", protected))
                return "execute", None
            state, encoded = row
            if state == "started":
                result = {"error": "ExecutionInterrupted", "message": "A prior execution attempt was interrupted; it was not repeated."}
                cached = {"status": "failed", "result": result}
                encoded = json.dumps(cached, separators=(",", ":"), ensure_ascii=False)
                db.execute("UPDATE executions SET state='result_ready',result_json=?,protected_lease=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                           (encoded, protected, job_id))
                return "retry", cached
            if state in {"result_ready", "delivery_unknown"} and encoded:
                db.execute("UPDATE executions SET protected_lease=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                           (protected, job_id))
                cached = json.loads(encoded)
                if not isinstance(cached, dict) or set(cached) != {"status", "result"}:
                    raise RuntimeError("Execution journal result is malformed")
                return "retry", cached
            if state == "acknowledged":
                return "acknowledged", None
            raise RuntimeError("Unknown execution journal state")

    def save_result(self, job_id: str, lease_token: str, status: str, result: dict[str, Any]) -> None:
        if status not in {"succeeded", "failed"}:
            raise ValueError("Invalid result status")
        encoded = json.dumps(result, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        protected = self.protector.protect(lease_token.encode("utf-8"))
        with self._connect() as db:
            changed = db.execute(
                "UPDATE executions SET state='result_ready',result_json=?,protected_lease=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=? AND state='started'",
                (json.dumps({"status": status, "result": result}, separators=(",", ":"), ensure_ascii=False), protected, job_id),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Execution journal state changed unexpectedly")

    def pending(self) -> list[tuple[str, str, dict[str, Any]]]:
        items = []
        with self._connect() as db:
            rows = db.execute("SELECT job_id,result_json,protected_lease FROM executions WHERE state IN ('result_ready','delivery_unknown') AND protected_lease IS NOT NULL").fetchall()
            for job_id, encoded, protected in rows:
                token = self.protector.unprotect(protected).decode("utf-8")
                value = json.loads(encoded)
                items.append((job_id, token, value))
        return items

    def mark_delivery_unknown(self, job_id: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE executions SET state='delivery_unknown',updated_at=CURRENT_TIMESTAMP WHERE job_id=? AND state='result_ready'", (job_id,))

    def acknowledge(self, job_id: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE executions SET state='acknowledged',protected_lease=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?", (job_id,))

    def pending_count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM executions WHERE state IN ('result_ready','delivery_unknown')").fetchone()[0])
