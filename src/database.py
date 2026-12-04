"""SQLite relational persistence, SHA-256 file index, and FTS5/BM25 chunk retrieval."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import MAX_STUDY_CHARS
from src.schemas import ExamResult, Question

DEFAULT_DB_PATH: Path = Path("data") / "uned_tutor.db"

_STOPWORDS: frozenset[str] = frozenset({
    "a", "al", "and", "con", "de", "del", "el", "en", "es", "in",
    "la", "las", "lo", "los", "o", "of", "para", "por", "su", "sus",
    "the", "to", "un", "una", "y",
})


def _build_fts_query(topic: str) -> str:
    """Convert a free-text topic into a safe FTS5 OR query with Spanish plural stems."""
    raw_tokens = re.findall(r"[^\W_]+", topic.lower(), flags=re.UNICODE)
    tokens = [t for t in raw_tokens if len(t) >= 2 and t not in _STOPWORDS]
    if not tokens:
        tokens = [t for t in raw_tokens if t]

    terms: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        candidates = [token]
        if len(token) >= 5 and token.endswith("es"):
            candidates.append(token[:-2])
        if len(token) >= 4 and token.endswith("s"):
            candidates.append(token[:-1])
        for cand in candidates:
            if cand and cand not in seen:
                seen.add(cand)
                terms.append(f'"{cand}"*')

    return " OR ".join(terms)


class TutorDatabase:
    """Manages SQLite persistence for sessions, question logs, and FTS5 document index."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.execute("PRAGMA busy_timeout = 5000;")
        self._create_tables()

    def __enter__(self) -> TutorDatabase:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    def _create_tables(self) -> None:
        """Initialize relational tables and the FTS5 virtual table if absent."""
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    is_math INTEGER NOT NULL,
                    total_questions INTEGER NOT NULL,
                    correct_count INTEGER NOT NULL,
                    uned_score REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS question_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    topic TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    user_answer TEXT NOT NULL,
                    correct_answer TEXT NOT NULL,
                    is_correct INTEGER NOT NULL,
                    explanation TEXT NOT NULL,
                    is_verified INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS indexed_files (
                    file_path TEXT PRIMARY KEY,
                    subject TEXT,
                    file_hash TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    indexed_at TEXT NOT NULL
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks USING fts5(
                    file_path UNINDEXED,
                    subject UNINDEXED,
                    page_num UNINDEXED,
                    content,
                    tokenize = 'unicode61 remove_diacritics 2'
                );
                """
            )

    def save_session(
        self,
        result: ExamResult,
        timestamp: str | None = None,
    ) -> int:
        """Persist a completed exam round into `sessions` and return its row id."""
        ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO sessions (
                    timestamp, topic, is_math, total_questions, correct_count, uned_score
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    result.tema,
                    int(result.es_mate),
                    result.total_preguntas,
                    result.aciertos,
                    result.nota_sobre_10,
                ),
            )
            return int(cursor.lastrowid)

    def log_question(
        self,
        session_id: int,
        topic: str,
        question: Question,
        user_answer: str,
        is_correct: bool,
    ) -> int:
        """Persist an answered question into `question_logs` and return its row id."""
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO question_logs (
                    session_id, topic, question_text, user_answer,
                    correct_answer, is_correct, explanation, is_verified
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    topic,
                    question.pregunta,
                    user_answer,
                    question.correcta,
                    int(is_correct),
                    question.explicacion,
                    int(question.verified),
                ),
            )
            return int(cursor.lastrowid)

    def get_topic_stats(self, topic: str | None = None) -> list[dict[str, Any]]:
        """Aggregate session count, accuracy, and average UNED score grouped by topic."""
        query = """
            SELECT
                topic,
                COUNT(*) AS session_count,
                SUM(total_questions) AS total_questions,
                SUM(correct_count) AS total_correct,
                ROUND(AVG(uned_score), 2) AS avg_score
            FROM sessions
        """
        params: tuple[Any, ...] = ()
        if topic is not None:
            query += " WHERE LOWER(topic) = LOWER(?)"
            params = (topic,)
        query += " GROUP BY topic ORDER BY session_count DESC, topic ASC"

        rows = self._conn.execute(query, params).fetchall()
        stats: list[dict[str, Any]] = []
        for row in rows:
            total_q = row["total_questions"] or 0
            total_c = row["total_correct"] or 0
            accuracy = round((total_c / total_q) * 100, 2) if total_q else 0.0
            stats.append(
                {
                    "topic": row["topic"],
                    "session_count": row["session_count"],
                    "total_questions": total_q,
                    "total_correct": total_c,
                    "accuracy_pct": accuracy,
                    "avg_score": row["avg_score"],
                }
            )
        return stats

    def get_pending_mistakes(
        self,
        topic: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Return incorrect question logs for spaced-repetition review, newest first."""
        query = """
            SELECT
                q.id,
                q.session_id,
                s.timestamp,
                q.topic,
                q.question_text,
                q.user_answer,
                q.correct_answer,
                q.explanation,
                q.is_verified
            FROM question_logs q
            JOIN sessions s ON s.id = q.session_id
            WHERE q.is_correct = 0
        """
        params: list[Any] = []
        if topic is not None:
            query += " AND LOWER(q.topic) = LOWER(?)"
            params.append(topic)
        query += " ORDER BY q.id DESC LIMIT ?"
        params.append(limit)

        rows = self._conn.execute(query, tuple(params)).fetchall()
        return [
            {
                "id": row["id"],
                "session_id": row["session_id"],
                "timestamp": row["timestamp"],
                "topic": row["topic"],
                "question_text": row["question_text"],
                "user_answer": row["user_answer"],
                "correct_answer": row["correct_answer"],
                "explanation": row["explanation"],
                "is_verified": bool(row["is_verified"]),
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Persistent SHA-256 PDF Index & FTS5/BM25 Chunk Retrieval
    # ------------------------------------------------------------------

    def get_indexed_files(self) -> dict[str, dict[str, Any]]:
        """Return metadata of all indexed PDFs keyed by normalized file_path."""
        rows = self._conn.execute(
            "SELECT file_path, subject, file_hash, page_count, indexed_at FROM indexed_files"
        ).fetchall()
        return {
            row["file_path"]: {
                "subject": row["subject"],
                "file_hash": row["file_hash"],
                "page_count": row["page_count"],
                "indexed_at": row["indexed_at"],
            }
            for row in rows
        }

    def is_file_up_to_date(self, file_path: str | Path, file_hash: str) -> bool:
        """Return True if file_path is already indexed with the exact same SHA-256 hash."""
        row = self._conn.execute(
            "SELECT file_hash FROM indexed_files WHERE file_path = ?",
            (str(file_path),),
        ).fetchone()
        return row is not None and row["file_hash"] == file_hash

    def remove_file_index(self, file_path: str | Path) -> None:
        """Delete a file's metadata and all associated FTS5 chunks."""
        key = str(file_path)
        with self._conn:
            self._conn.execute("DELETE FROM document_chunks WHERE file_path = ?", (key,))
            self._conn.execute("DELETE FROM indexed_files WHERE file_path = ?", (key,))

    def sync_removed_files(self, active_paths: set[str]) -> int:
        """Remove stale entries from SQLite for PDFs that were deleted from disk."""
        indexed = set(self.get_indexed_files().keys())
        stale = indexed - active_paths
        for path_str in stale:
            self.remove_file_index(path_str)
        return len(stale)

    def upsert_indexed_file(
        self,
        file_path: str | Path,
        subject: str | None,
        file_hash: str,
        page_count: int,
        chunks: list[tuple[int, str]],
        indexed_at: str | None = None,
    ) -> None:
        """Replace chunks for a modified/new PDF and update its SHA-256 index record."""
        key = str(file_path)
        subject_val = subject or "general"
        ts = indexed_at or datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._conn:
            self._conn.execute("DELETE FROM document_chunks WHERE file_path = ?", (key,))
            if chunks:
                self._conn.executemany(
                    "INSERT INTO document_chunks (file_path, subject, page_num, content) VALUES (?, ?, ?, ?)",
                    [(key, subject_val, page_num, text) for page_num, text in chunks if text.strip()],
                )
            self._conn.execute(
                """
                INSERT INTO indexed_files (file_path, subject, file_hash, page_count, indexed_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    subject = excluded.subject,
                    file_hash = excluded.file_hash,
                    page_count = excluded.page_count,
                    indexed_at = excluded.indexed_at
                """,
                (key, subject_val, file_hash, page_count, ts),
            )

    def _has_subject_chunks(self, subject: str) -> bool:
        """Return True if at least one chunk exists for the given subject."""
        row = self._conn.execute(
            "SELECT 1 FROM document_chunks WHERE subject = ? LIMIT 1",
            (subject,),
        ).fetchone()
        return row is not None

    def search_chunks(
        self,
        topic: str,
        subject: str | None = None,
        max_chars: int = MAX_STUDY_CHARS,
        top_k: int = 25,
    ) -> list[dict[str, Any]]:
        """Retrieve the most relevant chunks for `topic` via FTS5 BM25 with multi-book coverage.

        Filters by `subject` when documents exist in that subject namespace; otherwise
        falls back to a global search across all indexed documents.
        """
        effective_subject = subject if (subject and self._has_subject_chunks(subject)) else None
        fts_query = _build_fts_query(topic)

        rows: list[sqlite3.Row] = []
        if fts_query:
            sql = (
                "SELECT file_path, subject, page_num, content, bm25(document_chunks) AS score "
                "FROM document_chunks WHERE document_chunks MATCH ?"
            )
            params: list[Any] = [fts_query]
            if effective_subject is not None:
                sql += " AND subject = ?"
                params.append(effective_subject)
            sql += " ORDER BY score ASC, page_num ASC LIMIT ?"
            params.append(max(top_k * 3, 60))

            try:
                rows = self._conn.execute(sql, tuple(params)).fetchall()
            except sqlite3.OperationalError:
                rows = []

            if not rows and effective_subject is not None:
                # Global fallback if subject-scoped FTS search yielded no matches
                fallback_sql = (
                    "SELECT file_path, subject, page_num, content, bm25(document_chunks) AS score "
                    "FROM document_chunks WHERE document_chunks MATCH ? "
                    "ORDER BY score ASC, page_num ASC LIMIT ?"
                )
                try:
                    rows = self._conn.execute(
                        fallback_sql, (fts_query, max(top_k * 3, 60))
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []

        if not rows:
            # Structural fallback when no lexical match exists (e.g. generic topic)
            fallback_sql = (
                "SELECT file_path, subject, page_num, content, 0.0 AS score "
                "FROM document_chunks"
            )
            params_fb: list[Any] = []
            if effective_subject is not None:
                fallback_sql += " WHERE subject = ?"
                params_fb.append(effective_subject)
            fallback_sql += " ORDER BY file_path ASC, page_num ASC LIMIT ?"
            params_fb.append(max(top_k * 3, 60))
            rows = self._conn.execute(fallback_sql, tuple(params_fb)).fetchall()

        if not rows:
            return []

        return self._select_diverse_chunks(rows, max_chars=max_chars, top_k=top_k)

    @staticmethod
    def _select_diverse_chunks(
        rows: list[sqlite3.Row],
        max_chars: int,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """Ensure top-ranked chunks represent all matching books within the char budget."""
        selected: list[dict[str, Any]] = []
        used_keys: set[tuple[str, int]] = set()
        seen_files: set[str] = set()
        used_chars = 0

        def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
            return {
                "file_path": row["file_path"],
                "subject": row["subject"],
                "page_num": row["page_num"],
                "content": row["content"],
                "score": float(row["score"]),
            }

        # Pass 1: take the best-scoring chunk from every distinct matching book first
        for row in rows:
            if len(selected) >= top_k:
                break
            fpath = row["file_path"]
            if fpath in seen_files:
                continue
            item = _row_to_dict(row)
            text_len = len(item["content"])
            if used_chars + text_len <= max_chars or not selected:
                if used_chars + text_len > max_chars:
                    item["content"] = item["content"][:max_chars]
                    text_len = len(item["content"])
                selected.append(item)
                used_keys.add((fpath, row["page_num"]))
                seen_files.add(fpath)
                used_chars += text_len

        # Pass 2: fill remaining budget in global BM25 rank order
        for row in rows:
            if len(selected) >= top_k or used_chars >= max_chars:
                break
            key = (row["file_path"], row["page_num"])
            if key in used_keys:
                continue
            item = _row_to_dict(row)
            remaining = max_chars - used_chars
            if len(item["content"]) > remaining:
                if remaining < 200:
                    continue
                item["content"] = item["content"][:remaining]
            selected.append(item)
            used_keys.add(key)
            used_chars += len(item["content"])

        return selected
