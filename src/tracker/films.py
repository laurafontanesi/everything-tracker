"""Films into the database: IMDb ratings and watchlist, RYM film ratings, my Movies to Watch sheet."""
import html
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd

from .config import FILMS, IMDB_FULL, MOVIES_TO_WATCH

IMDB_ID = re.compile(r"tt\d+")


def strip_bom(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip("﻿\"") for c in df.columns]
    return df


def imdb_ratings_export(folder: Path = FILMS) -> Path:
    """IMDb's ratings export: a CSV named by a UUID, with a 'Const' column; the newest one wins."""
    for path in sorted(folder.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True):
        if "Const" in path.read_text(encoding="utf-8", errors="ignore").splitlines()[0]:
            return path
    raise FileNotFoundError(f"No IMDb ratings export (CSV with a Const column) in {folder}")


def load_imdb(con: sqlite3.Connection, folder: Path = FILMS, full: Path = IMDB_FULL) -> dict:
    """Titles and ratings from the ratings export, plus newer ratings and the watchlist from the full download."""
    df = pd.read_csv(imdb_ratings_export(folder), dtype=str, keep_default_na=False)
    rows = [(r["Const"], r["Title"], r["Original Title"], int(r["Year"]) if r["Year"].isdigit() else None,
             r["Title Type"], r["Genres"], r["Directors"],
             int(r["Runtime (mins)"]) if r["Runtime (mins)"].isdigit() else None,
             float(r["IMDb Rating"]) if r["IMDb Rating"] else None) for _, r in df.iterrows()]
    con.executemany("INSERT INTO films (imdb_id, title, original_title, year, kind, genres, directors, runtime, imdb_rating)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(imdb_id) DO UPDATE SET title = excluded.title,"
                    " original_title = excluded.original_title, year = excluded.year, kind = excluded.kind,"
                    " genres = excluded.genres, directors = excluded.directors, runtime = excluded.runtime,"
                    " imdb_rating = excluded.imdb_rating", rows)
    con.executemany("INSERT OR REPLACE INTO imdb_ratings VALUES (?, ?, ?)",
                    [(r["Const"], int(r["Your Rating"]), r["Date Rated"]) for _, r in df.iterrows()])
    counts = {"rated": len(df), "newer_ratings": 0, "watchlist": 0}
    ratings_csv = full / "IMDbRatings.UserRatingsData" / "IMDbRatings.UserRatings.csv"
    if ratings_csv.exists():
        extra = strip_bom(pd.read_csv(ratings_csv, dtype=str))
        extra = extra[~extra["Title ID"].isin(df["Const"])]
        con.executemany("INSERT OR IGNORE INTO films (imdb_id) VALUES (?)", [(i,) for i in extra["Title ID"]])
        con.executemany("INSERT OR REPLACE INTO imdb_ratings VALUES (?, ?, ?)",
                        [(r["Title ID"], int(r["Rating"]), r["Last Modified Date"][:10]) for _, r in extra.iterrows()])
        counts["newer_ratings"] = len(extra)
    lists = full / "IMDb.List" / "IMDb.List.json"
    if lists.exists():
        for lst in json.loads(lists.read_text()).get("Lists", []):
            if lst.get("List Class") == "WATCHLIST":
                items = [(it["Entity Identifier"], it.get("Creation Date", "")[:10]) for it in lst.get("Items", [])]
                con.executemany("INSERT OR IGNORE INTO films (imdb_id) VALUES (?)", [(i,) for i, _ in items])
                con.executemany("INSERT INTO watchlist (imdb_id, sources, added_on) VALUES (?, 'imdb', ?)"
                                " ON CONFLICT(imdb_id) DO UPDATE SET added_on = excluded.added_on,"
                                " sources = CASE WHEN instr(watchlist.sources, 'imdb') THEN watchlist.sources"
                                " ELSE watchlist.sources || ',imdb' END", items)
                counts["watchlist"] = len(items)
    con.commit()
    return counts


def load_movies_to_watch(con: sqlite3.Connection, path: Path = MOVIES_TO_WATCH) -> int:
    """My own watchlist sheet: films not yet marked watched join the watchlist, with their note."""
    if not path.exists():
        return 0
    df = pd.read_excel(path, sheet_name=0, dtype=str).fillna("")
    n = 0
    for _, r in df.iterrows():
        found = IMDB_ID.search(r.get("IMDB link", ""))
        if not found or r.get("Watched", "").strip():
            continue
        con.execute("INSERT OR IGNORE INTO films (imdb_id) VALUES (?)", (found.group(),))
        con.execute("INSERT INTO watchlist (imdb_id, sources, note) VALUES (?, 'xlsx', ?)"
                    " ON CONFLICT(imdb_id) DO UPDATE SET note = excluded.note,"
                    " sources = CASE WHEN instr(watchlist.sources, 'xlsx') THEN watchlist.sources"
                    " ELSE watchlist.sources || ',xlsx' END", (found.group(), r.get("Where to watch", "").strip()))
        n += 1
    con.commit()
    return n


def load_rym(con: sqlite3.Connection, folder: Path = FILMS) -> int:
    exports = sorted(folder.glob("export_film_catalog*.txt"), key=lambda p: p.stat().st_mtime)
    if not exports:
        raise FileNotFoundError(f"No RYM film export (export_film_catalog*.txt) in {folder}")
    df = pd.read_csv(exports[-1], dtype=str, keep_default_na=False)
    rows = [(int(r["Film_ID"]), html.unescape(r["Title"]), int(r["Release_Date"][:4]) if r["Release_Date"][:4].isdigit() else None,
             r["Catalog_Date"], int(r["Rating"]) if r["Rating"].isdigit() and int(r["Rating"]) > 0 else None)
            for _, r in df.iterrows()]
    con.executemany("INSERT OR REPLACE INTO rym_films VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()
    return len(rows)


def run(con: sqlite3.Connection) -> None:
    counts = load_imdb(con)
    print(f"IMDb: {counts['rated']} rated titles, {counts['newer_ratings']} newer ratings, {counts['watchlist']} on the watchlist")
    print(f"Movies to Watch.xlsx: {load_movies_to_watch(con)} films added to the watchlist")
    print(f"RYM: {load_rym(con)} films")
