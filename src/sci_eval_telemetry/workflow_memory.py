"""Zero-token SQLite FTS5 cross-workflow decision and telemetry memory index."""
from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")


def chunk_markdown(markdown_text: str, *, max_chars: int = 1200) -> list[tuple[str, str]]:
    """Split markdown text along `##` / `###` headings into compact searchable sections."""
    chunks: list[tuple[str, str]] = []
    current_heading = "Overview"
    buf: list[str] = []

    def _flush() -> None:
        body = "\n".join(buf).strip()
        if len(body) < 20:
            return
        if len(body) > max_chars:
            body = body[: max_chars - 16].rstrip() + "\n...(truncated)"
        chunks.append((current_heading, body))

    for raw in (markdown_text or "").splitlines():
        stripped = raw.strip()
        if stripped.startswith(("## ", "### ")):
            _flush()
            current_heading = stripped.lstrip("# ").strip()[:100] or "Overview"
            buf = []
        else:
            buf.append(raw)
    _flush()
    return chunks


def build_memory_index(
    db_path: Path,
    sources: list[tuple[str, Path]],
    *,
    max_chunks: int = 1800,
) -> dict[str, Any]:
    """Index `(project_label, markdown_path)` pairs into a SQLite FTS5 (`unicode61`) database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, path TEXT NOT NULL, heading TEXT NOT NULL, content TEXT NOT NULL, sha256 TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(project, heading, content, content='docs', content_rowid='id', tokenize='unicode61')"
        )

        rows: list[tuple[str, str, str, str, str]] = []
        files_indexed = 0
        for project, path in sources:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:16]
            chunks = chunk_markdown(text)
            if not chunks:
                continue
            files_indexed += 1
            for heading, body in chunks:
                if len(rows) >= max_chunks:
                    break
                rows.append((project, path.as_posix(), heading, body, digest))
            if len(rows) >= max_chunks:
                break

        conn.executemany(
            "INSERT INTO docs (project, path, heading, content, sha256) VALUES (?, ?, ?, ?, ?)",
            rows,
        )
        conn.execute("INSERT INTO docs_fts(docs_fts) VALUES('rebuild')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('built_at', ?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "ok": True,
        "db_path": str(db_path),
        "files_indexed": files_indexed,
        "chunks_indexed": len(rows),
    }


def query_memory_index(
    db_path: Path,
    query: str,
    *,
    project: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Run sub-10ms BM25 retrieval over the indexed cross-workflow memory database."""
    if not db_path.is_file():
        return {"ok": False, "error": f"Memory index not found: {db_path}", "results": []}

    tokens = TOKEN_RE.findall(query.lower())
    if not tokens:
        return {"ok": True, "query": query, "latency_ms": 0.0, "results": []}

    fts_expr = " OR ".join(f'"{t}"' for t in tokens[:8])
    t0 = time.perf_counter()
    conn = sqlite3.connect(str(db_path))
    try:
        sql = (
            "SELECT d.project, d.path, d.heading, d.content, bm25(docs_fts) AS rank "
            "FROM docs_fts JOIN docs d ON docs_fts.rowid = d.id "
            "WHERE docs_fts MATCH ?"
        )
        params: list[Any] = [fts_expr]
        if project:
            sql += " AND d.project = ?"
            params.append(project)
        sql += " ORDER BY rank LIMIT ?"
        params.append(max(1, limit))
        fetched = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return {
        "ok": True,
        "query": query,
        "latency_ms": elapsed_ms,
        "results": [
            {
                "project": row[0],
                "path": row[1],
                "heading": row[2],
                "snippet": row[3][:240].replace("\n", " "),
                "bm25": round(float(row[4]), 4),
            }
            for row in fetched
        ],
    }
