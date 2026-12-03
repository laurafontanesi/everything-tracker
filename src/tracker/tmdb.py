"""TMDB details for every film in the database, and where the watchlist can be watched.

Watch offers come from JustWatch through TMDB. Films already looked up are skipped;
offers are refreshed when older than OFFERS_MAX_AGE_DAYS.
"""
import datetime as dt
import sqlite3

import requests

from .clients import TMDB

REGION = "CH"
OFFERS_MAX_AGE_DAYS = 7
POSTER = "https://image.tmdb.org/t/p/w342"


def films_to_look_up(con: sqlite3.Connection, refresh: bool) -> list[str]:
    where = "" if refresh else " WHERE tmdb_id IS NULL"
    return [i for (i,) in con.execute(f"SELECT imdb_id FROM films{where} ORDER BY imdb_id")]


def save_details(con: sqlite3.Connection, imdb_id: str, kind: str, rec: dict) -> None:
    title = rec.get("title") or rec.get("name") or ""
    original = rec.get("original_title") or rec.get("original_name") or ""
    date = rec.get("release_date") or rec.get("first_air_date") or ""
    poster = POSTER + rec["poster_path"] if rec.get("poster_path") else ""
    con.execute("UPDATE films SET tmdb_id = ?, tmdb_kind = ?, tmdb_title = ?, tmdb_original_title = ?,"
                " release_date = ?, poster = ?, title = CASE WHEN title = '' THEN ? ELSE title END,"
                " original_title = CASE WHEN original_title = '' THEN ? ELSE original_title END,"
                " year = COALESCE(year, ?) WHERE imdb_id = ?",
                (rec.get("id", 0), kind, title, original, date, poster, title, original,
                 int(date[:4]) if date[:4].isdigit() else None, imdb_id))


def look_up_films(con: sqlite3.Connection, tmdb: TMDB, refresh: bool = False) -> None:
    todo = films_to_look_up(con, refresh)
    print(f"  {len(todo)} films to look up on TMDB")
    for i, imdb_id in enumerate(todo, 1):
        try:
            kind, rec = tmdb.find(imdb_id)
        except requests.RequestException as error:
            print(f"  skipped {imdb_id} (will retry next run): {error}")
            continue
        save_details(con, imdb_id, kind, rec)
        if i % 200 == 0:
            con.commit()
            print(f"  TMDB: {i}")
    con.commit()


def offers_to_check(con: sqlite3.Connection, refresh: bool) -> list[tuple[str, str, int]]:
    """Watchlist films with a TMDB entry whose offers are missing or older than a week."""
    cutoff = (dt.date.today() - dt.timedelta(days=OFFERS_MAX_AGE_DAYS)).isoformat()
    rows = con.execute(
        "SELECT w.imdb_id, f.tmdb_kind, f.tmdb_id, MAX(o.checked_on) FROM watchlist w"
        " JOIN films f ON f.imdb_id = w.imdb_id LEFT JOIN watch_offers o ON o.imdb_id = w.imdb_id"
        " WHERE f.tmdb_id > 0 GROUP BY w.imdb_id").fetchall()
    return [(i, k, t) for i, k, t, checked in rows if refresh or checked is None or checked < cutoff]


def save_offers(con: sqlite3.Connection, imdb_id: str, offers: dict, today: str) -> None:
    con.execute("DELETE FROM watch_offers WHERE imdb_id = ?", (imdb_id,))
    rows = [(imdb_id, kind, provider, today) for kind, names in offers.items() for provider in dict.fromkeys(names)]
    con.executemany("INSERT OR IGNORE INTO watch_offers VALUES (?, ?, ?, ?)", rows or [(imdb_id, "none", "", today)])


def check_offers(con: sqlite3.Connection, tmdb: TMDB, refresh: bool = False) -> None:
    todo = offers_to_check(con, refresh)
    today = dt.date.today().isoformat()
    print(f"  {len(todo)} watchlist films to check for offers in {REGION}")
    for imdb_id, kind, tmdb_id in todo:
        try:
            offers = tmdb.providers(kind, tmdb_id, REGION)
        except requests.RequestException as error:
            print(f"  skipped {imdb_id} (will retry next run): {error}")
            continue
        save_offers(con, imdb_id, offers, today)
    con.commit()


def run(con: sqlite3.Connection, env: dict, refresh: bool = False) -> None:
    if not env.get("TMDB_API_KEY"):
        print("TMDB skipped: TMDB_API_KEY missing in private/.env")
        return
    tmdb = TMDB(env["TMDB_API_KEY"], refresh)
    print("Films (TMDB details)...")
    look_up_films(con, tmdb, refresh)
    print("Watchlist (where to watch)...")
    check_offers(con, tmdb, refresh)
