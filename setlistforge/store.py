"""SQLite store for Setlist Forge.

Saves analysed setlists and the song library so a band can keep its
repertoire and its past shows in one place.  Everything stays on this
machine.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "setlistforge.db"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    venue TEXT,
    show_date TEXT,
    band TEXT,
    slot_minutes REAL,
    set_count INTEGER,
    score INTEGER,
    band_label TEXT,
    overall_summary TEXT,
    payload TEXT NOT NULL,
    rating INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS songs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    artist TEXT DEFAULT '',
    key TEXT,
    bpm INTEGER,
    length_sec INTEGER,
    energy INTEGER,
    tags TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(title, artist, key)
);

CREATE TABLE IF NOT EXISTS set_songs (
    set_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    song_id INTEGER NOT NULL,
    PRIMARY KEY (set_id, position)
);
"""


def db_path() -> str:
    return os.environ.get("SETLISTFORGE_DB") or DEFAULT_DB


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    """Open the database, creating the folder and schema if needed."""
    target = path or db_path()
    folder = os.path.dirname(os.path.abspath(target))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def save_set(result: Dict, brief_text: str = "") -> int:
    """Store an analysis and return its id."""
    brief = result.get("brief", {})
    score = result.get("score", {})
    summary = result.get("summary", {})
    connection = connect()
    try:
        cursor = connection.execute(
            """INSERT INTO sets (name, venue, show_date, band, slot_minutes, set_count,
                   score, band_label, overall_summary, payload, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                brief.get("name") or "Untitled set",
                brief.get("venue") or "",
                brief.get("date") or "",
                brief.get("band") or "",
                brief.get("slot_minutes"),
                brief.get("sets") or 1,
                score.get("overall"),
                score.get("band", {}).get("label", ""),
                summary.get("headline", ""),
                json.dumps(result, ensure_ascii=False),
                brief_text[:4000],
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        set_id = int(cursor.lastrowid)
        for plan in result.get("sets", []):
            for entry in plan["songs"]:
                song_id = upsert_song(entry, connection)
                connection.execute(
                    "INSERT OR REPLACE INTO set_songs (set_id, position, song_id) VALUES (?, ?, ?)",
                    (set_id, entry["position"], song_id),
                )
        connection.commit()
        return set_id
    finally:
        connection.close()


def upsert_song(entry: Dict, connection: Optional[sqlite3.Connection] = None) -> int:
    """Add a song to the library, or return the existing one."""
    own = connection is None
    if own:
        connection = connect()
    try:
        row = connection.execute(
            "SELECT id FROM songs WHERE title = ? AND IFNULL(artist, '') = ? AND IFNULL(key, '') = ?",
            (entry.get("title", ""), entry.get("artist") or "", entry.get("key") or ""),
        ).fetchone()
        if row:
            return int(row["id"])
        cursor = connection.execute(
            """INSERT INTO songs (title, artist, key, bpm, length_sec, energy, tags, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                entry.get("title", ""),
                entry.get("artist") or "",
                entry.get("key"),
                entry.get("bpm"),
                entry.get("length_sec"),
                entry.get("energy"),
                "; ".join(entry.get("tags") or []),
                entry.get("notes") or "",
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)
    finally:
        if own:
            connection.close()


def list_sets() -> List[Dict]:
    """Saved setlists, newest first."""
    connection = connect()
    try:
        rows = connection.execute(
            """SELECT id, name, venue, show_date, band, slot_minutes, set_count,
                      score, band_label, overall_summary, rating, created_at
               FROM sets ORDER BY id DESC"""
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_set(set_id: int) -> Optional[Dict]:
    """One saved setlist with its full analysis."""
    connection = connect()
    try:
        row = connection.execute("SELECT * FROM sets WHERE id = ?", (set_id,)).fetchone()
        if not row:
            return None
        record = dict(row)
        record["result"] = json.loads(record.pop("payload"))
        return record
    finally:
        connection.close()


def delete_set(set_id: int) -> bool:
    connection = connect()
    try:
        cursor = connection.execute("DELETE FROM sets WHERE id = ?", (set_id,))
        connection.execute("DELETE FROM set_songs WHERE set_id = ?", (set_id,))
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def rate_set(set_id: int, rating: int, notes: str = "") -> bool:
    connection = connect()
    try:
        cursor = connection.execute(
            "UPDATE sets SET rating = ?, notes = ? WHERE id = ?",
            (max(0, min(5, int(rating))), notes, set_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def list_songs() -> List[Dict]:
    connection = connect()
    try:
        rows = connection.execute(
            "SELECT id, title, artist, key, bpm, length_sec, energy, tags FROM songs ORDER BY title"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()
