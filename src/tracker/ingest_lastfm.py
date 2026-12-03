"""Scrobbles into the database: first from the Last.fm export, then newer ones from the API."""
import sqlite3
from pathlib import Path

import pandas as pd

from .config import EXPORTS, VALID_FROM_UTS
from .clients import LastFM

COLUMNS = ["uts", "artist", "artist_mbid", "album", "album_mbid", "track", "track_mbid"]


def latest_export(folder: Path = EXPORTS / "music") -> Path:
    files = sorted(folder.glob("scrobbles-*.csv"))
    if not files:
        raise FileNotFoundError(f"No scrobbles-*.csv in {folder}")
    return files[-1]


def read_export(path: Path) -> pd.DataFrame:
    """Read the export CSV; empty fields stay empty strings, not NaN."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = df[COLUMNS].copy()
    df["uts"] = df["uts"].astype(int)
    df["valid"] = (df["uts"] >= VALID_FROM_UTS).astype(int)
    return df


def insert(con: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Insert rows not yet in the database; returns the number of new rows."""
    before = con.execute("SELECT COUNT(*) FROM scrobbles").fetchone()[0]
    rows = df[COLUMNS + ["valid"]].itertuples(index=False, name=None)
    con.executemany(
        "INSERT OR IGNORE INTO scrobbles (uts, artist, artist_mbid, album, album_mbid,"
        " track, track_mbid, valid) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.commit()
    return con.execute("SELECT COUNT(*) FROM scrobbles").fetchone()[0] - before


def api_item_to_row(item: dict) -> dict:
    return {
        "uts": int(item["date"]["uts"]),
        "artist": item["artist"]["#text"],
        "artist_mbid": item["artist"].get("mbid", ""),
        "album": item["album"]["#text"],
        "album_mbid": item["album"].get("mbid", ""),
        "track": item["name"],
        "track_mbid": item.get("mbid", ""),
    }


def sync_api(con: sqlite3.Connection, api_key: str, user: str) -> int:
    """Fetch scrobbles newer than the newest one in the database."""
    newest = con.execute("SELECT MAX(uts) FROM scrobbles").fetchone()[0] or 0
    rows = [api_item_to_row(item) for item in LastFM(api_key).recent_tracks(user, newest + 1)]
    if not rows:
        return 0
    df = pd.DataFrame(rows)
    df["valid"] = (df["uts"] >= VALID_FROM_UTS).astype(int)
    return insert(con, df)


def run(con: sqlite3.Connection, env: dict) -> None:
    path = latest_export()
    added = insert(con, read_export(path))
    print(f"Export {path.name}: {added} new scrobbles")
    if env.get("LASTFM_API_KEY") and env.get("LASTFM_USER"):
        added = sync_api(con, env["LASTFM_API_KEY"], env["LASTFM_USER"])
        print(f"Last.fm API: {added} new scrobbles")
    else:
        print("Last.fm API skipped: LASTFM_API_KEY or LASTFM_USER missing in private/.env")
