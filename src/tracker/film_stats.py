"""Films on the private page: where my watchlist can be watched, and my ratings over time.

Where to watch: offers in Switzerland from TMDB (data from JustWatch), grouped by the services
listed in private/streaming.csv (provider,group with group = subscription, free or rent).
"""
import csv
import sqlite3
from pathlib import Path

import pandas as pd

from .config import STREAMING

GROUP_ORDER = ["mine", "rent", "elsewhere", "none", "unknown"]
TOP_DIRECTORS = 15
MIN_FILMS_PER_DIRECTOR = 3


def read_services(path: Path = STREAMING) -> dict[str, str]:
    """provider name (as TMDB writes it) -> subscription | free | rent."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["provider"].strip(): r["group"].strip() for r in csv.DictReader(f) if r.get("provider")}


def group_of(offers: list[dict], services: dict[str, str], known: bool) -> str:
    if not known:
        return "unknown"
    if not offers:
        return "none"
    mine = [services.get(o["provider"]) for o in offers]
    if "subscription" in mine or "free" in mine:
        return "mine"
    if "rent" in mine:
        return "rent"
    return "elsewhere"


def watchlist(con: sqlite3.Connection, services: dict[str, str]) -> dict:
    films = con.execute(
        "SELECT w.imdb_id, COALESCE(NULLIF(f.title, ''), f.tmdb_title), COALESCE(f.year, 0), f.poster, w.added_on,"
        " w.note, COALESCE(f.tmdb_id, 0) FROM watchlist w JOIN films f USING (imdb_id)"
        " WHERE w.imdb_id NOT IN (SELECT imdb_id FROM imdb_ratings)").fetchall()
    offers: dict[str, list] = {}
    checked = {}
    for imdb_id, kind, provider, day in con.execute("SELECT imdb_id, kind, provider, checked_on FROM watch_offers"):
        checked[imdb_id] = max(day, checked.get(imdb_id, ""))
        if provider:
            offers.setdefault(imdb_id, []).append({"provider": provider, "kind": kind,
                                                   "mine": services.get(provider, "")})
    items = []
    for imdb_id, title, year, poster, added, note, tmdb_id in films:
        own = offers.get(imdb_id, [])
        items.append({"imdb_id": imdb_id, "title": title or imdb_id, "year": year or None, "poster": poster,
                      "added": added, "note": note, "offers": own,
                      "group": group_of(own, services, tmdb_id > 0 and imdb_id in checked)})
    items.sort(key=lambda x: (GROUP_ORDER.index(x["group"]), x["added"] == "", x["added"]), reverse=False)
    counts = {g: sum(1 for x in items if x["group"] == g) for g in GROUP_ORDER}
    return {"items": items, "counts": counts, "checked_on": max(checked.values(), default=""),
            "services": sorted(services), "has_services": bool(services)}


def ratings(con: sqlite3.Connection) -> dict | None:
    df = pd.read_sql("SELECT i.rating, i.rated_on, f.year, f.kind, f.genres, f.directors, f.tmdb_kind"
                     " FROM imdb_ratings i JOIN films f USING (imdb_id)", con)
    if df.empty:
        return None
    df["tv"] = df["kind"].str.startswith("TV") | (df["tmdb_kind"] == "tv")
    films = df[~df["tv"]].copy()
    dist = [{"rating": r, "films": int((films["rating"] == r).sum()), "tv": int((df[df["tv"]]["rating"] == r).sum())}
            for r in range(1, 11)]
    df["rated_year"] = pd.to_numeric(df["rated_on"].str[:4], errors="coerce")
    per_year = [{"year": int(y), "count": int(len(g)), "mean": round(float(g["rating"].mean()), 2)}
                for y, g in df.dropna(subset=["rated_year"]).groupby("rated_year")]
    films["decade"] = (films["year"] // 10 * 10)
    decades = [{"decade": int(d), "count": int(len(g)), "mean": round(float(g["rating"].mean()), 2)}
               for d, g in films.dropna(subset=["decade"]).groupby("decade")]
    directors = films.assign(director=films["directors"].str.split(", ")).explode("director")
    directors = directors[directors["director"].fillna("") != ""]
    top_dir = (directors.groupby("director")["rating"].agg(["count", "mean"])
               .query("count >= @MIN_FILMS_PER_DIRECTOR").sort_values(["mean", "count"], ascending=False).head(TOP_DIRECTORS))
    genres = films.assign(genre=films["genres"].str.split(", ")).explode("genre")
    genres = genres[genres["genre"].fillna("") != ""]
    by_genre = genres.groupby("genre")["rating"].agg(["count", "mean"]).sort_values("count", ascending=False).head(12)
    return {"films": int(len(films)), "tv": int(df["tv"].sum()), "mean": round(float(films["rating"].mean()), 2),
            "distribution": dist, "per_year": per_year, "decades": decades,
            "directors": [{"name": n, "count": int(r["count"]), "mean": round(float(r["mean"]), 2)} for n, r in top_dir.iterrows()],
            "genres": [{"name": n, "count": int(r["count"]), "mean": round(float(r["mean"]), 2)} for n, r in by_genre.iterrows()]}


def agreement(con: sqlite3.Connection) -> dict | None:
    rows = con.execute("SELECT r.rating, i.rating FROM film_matches m JOIN rym_films r USING (rym_id)"
                       " JOIN imdb_ratings i ON i.imdb_id = m.imdb_id WHERE m.imdb_id != '' AND r.rating IS NOT NULL").fetchall()
    if not rows:
        return None
    diffs = [abs(a - b) for a, b in rows]
    return {"pairs": len(rows), "same": diffs.count(0), "one": diffs.count(1), "more": sum(d >= 2 for d in diffs),
            "rym_only": con.execute("SELECT COUNT(*) FROM film_matches m JOIN rym_films r USING (rym_id)"
                                    " WHERE m.imdb_id = '' AND r.rating IS NOT NULL").fetchone()[0]}


def build(con: sqlite3.Connection) -> dict:
    return {"watchlist": watchlist(con, read_services()) if con.execute("SELECT 1 FROM watchlist").fetchone() else None,
            "film_ratings": ratings(con), "film_agreement": agreement(con)}
