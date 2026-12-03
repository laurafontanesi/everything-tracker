"""Genres and styles per album, from Discogs.

Discogs lists each album under broad genres (e.g. Jazz) and finer styles (e.g. Fusion).
Albums looked up in an earlier run are skipped; --refresh looks them all up again.
"""
import re
import sqlite3
import unicodedata

import requests

from .clients import Discogs

TOP_ALBUMS = 2000


def norm(text: str) -> str:
    """Compare names loosely: no accents, case, brackets, Discogs suffixes like '(2)' or '*'."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]|\*", "", text)
    return re.sub(r"[^a-z0-9]", "", text.replace("&", "and"))


def split_title(title: str) -> tuple[str, str]:
    """Discogs search titles read 'Artist - Album'."""
    artist, _, album = title.partition(" - ")
    return (artist, album) if album else ("", title)


def same(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def best_match(results: list[dict], artist: str, album: str) -> dict | None:
    for result in results:
        found_artist, found_album = split_title(result.get("title", ""))
        if same(found_album, album) and (same(found_artist, artist) or norm(found_artist) == "various"):
            return result
    return None


def lookup(discogs: Discogs, artist: str, album: str) -> dict | None:
    """The album's master entry, or a single release when there is no master."""
    for kind in ("master", "release"):
        match = best_match(discogs.search(artist, album, kind), artist, album)
        if match:
            return match
    return None


def albums_to_do(con: sqlite3.Connection, limit: int, refresh: bool) -> list[tuple[str, str]]:
    rows = con.execute(
        "SELECT artist, album FROM scrobbles WHERE valid = 1 AND album != ''"
        " GROUP BY artist, album ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()
    done = set() if refresh else set(con.execute("SELECT artist, album FROM discogs_albums").fetchall())
    return [r for r in rows if r not in done]


def save(con: sqlite3.Connection, artist: str, album: str, match: dict | None) -> None:
    match = match or {}
    year = int(match["year"]) if str(match.get("year", "")).isdigit() else None
    con.execute("INSERT OR REPLACE INTO discogs_albums VALUES (?, ?, ?, ?, ?, ?)",
                (artist, album, match.get("id"), match.get("title", ""), year, match.get("country", "")))
    con.execute("DELETE FROM album_styles WHERE artist = ? AND album = ?", (artist, album))
    if match:
        rows = [(artist, album, "genre", g) for g in dict.fromkeys(match.get("genre", []))]
        rows += [(artist, album, "style", s) for s in dict.fromkeys(match.get("style", []))]
        con.executemany("INSERT INTO album_styles VALUES (?, ?, ?, ?)", rows)


def enrich_styles(con, discogs, limit: int = TOP_ALBUMS, refresh: bool = False) -> None:
    todo = albums_to_do(con, limit, refresh)
    print(f"  {len(todo)} albums to look up on Discogs")
    for i, (artist, album) in enumerate(todo, 1):
        try:
            match = lookup(discogs, artist, album)
        except requests.RequestException as error:
            print(f"  skipped {artist} – {album} (will retry next run): {error}")
            continue
        save(con, artist, album, match)
        if i % 100 == 0:
            con.commit()
            print(f"  Discogs: {i}")
    con.commit()


def run(con: sqlite3.Connection, env: dict, refresh: bool = False) -> None:
    if not env.get("DISCOGS_TOKEN"):
        print("Discogs skipped: DISCOGS_TOKEN missing in private/.env")
        return
    print("Albums (genres and styles from Discogs)...")
    enrich_styles(con, Discogs(env["DISCOGS_TOKEN"], refresh), refresh=refresh)
