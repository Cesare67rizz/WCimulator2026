"""
db.py — SQLite setup and historical data loader.

On first run, creates wc_predictor.db and loads data/historical_matches.csv.
Safe to call multiple times (idempotent via INSERT OR IGNORE).
"""

from __future__ import annotations

import sqlite3
import csv
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "wc_predictor.db"
CSV_PATH = Path(__file__).parent / "data" / "historical_matches.csv"


def get_connection() -> sqlite3.Connection:
    """Return a connection with row_factory set for dict-like access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables and seed historical data if not already present."""
    conn = get_connection()
    try:
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                year        INTEGER NOT NULL,
                stage       TEXT    NOT NULL,
                home_team   TEXT    NOT NULL,
                away_team   TEXT    NOT NULL,
                home_score  INTEGER NOT NULL,
                away_score  INTEGER NOT NULL,
                date        TEXT    NOT NULL,
                UNIQUE(year, home_team, away_team, date)
            )
        """)
        conn.commit()

        # Check if already seeded
        row = cur.execute("SELECT COUNT(*) FROM matches").fetchone()
        if row[0] > 0:
            return

        # Load CSV
        if not CSV_PATH.exists():
            raise FileNotFoundError(f"Historical data CSV not found: {CSV_PATH}")

        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = [
                (
                    int(r["year"]),
                    r["stage"].strip(),
                    r["home_team"].strip(),
                    r["away_team"].strip(),
                    int(r["home_score"]),
                    int(r["away_score"]),
                    r["date"].strip(),
                )
                for r in reader
            ]

        cur.executemany(
            """
            INSERT OR IGNORE INTO matches
                (year, stage, home_team, away_team, home_score, away_score, date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
        print(f"✓ Loaded {len(rows)} historical matches into {DB_PATH}")

    finally:
        conn.close()


def get_all_matches() -> list[dict]:
    """Return all historical matches as a list of dicts."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT * FROM matches ORDER BY date, id"
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_matches_by_team(team: str) -> list[dict]:
    """Return all matches involving a given team (home or away)."""
    conn = get_connection()
    try:
        cur = conn.execute(
            """
            SELECT * FROM matches
            WHERE home_team = ? OR away_team = ?
            ORDER BY date
            """,
            (team, team),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_matches_by_year(year: int) -> list[dict]:
    """Return all matches for a given World Cup year."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT * FROM matches WHERE year = ? ORDER BY date, id",
            (year,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    all_matches = get_all_matches()
    print(f"Total matches in DB: {len(all_matches)}")
    years = sorted({m["year"] for m in all_matches})
    for yr in years:
        count = sum(1 for m in all_matches if m["year"] == yr)
        print(f"  {yr}: {count} matches")
    print("\nSample rows:")
    for m in all_matches[:3]:
        print(f"  {m['date']} | {m['home_team']} {m['home_score']}-{m['away_score']} {m['away_team']} [{m['stage']}]")
