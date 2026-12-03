"""Which IMDb film is which RYM film.

Order: my own decisions (private/film_matches.csv), then exact title and year, then a loose
match on any known title with the year off by one. Loose matches are marked for review.
"""
import csv
import re
import sqlite3
import unicodedata
from pathlib import Path

from .config import FILM_OVERRIDES

ARTICLES = ("the ", "a ", "an ", "le ", "la ", "les ", "il ", "lo ", "l'", "el ", "der ", "die ", "das ")


def norm(title: str) -> str:
    """Lower case, no accents, no punctuation, no leading article, '&' as 'and'."""
    t = unicodedata.normalize("NFKD", str(title)).lower().replace("&", " and ")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r",\s*(the|a|an|le|la|les|il|lo|el|der|die|das)$", "", t.strip())   # "Strada, La"
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t)).strip()
    for article in ARTICLES:
        if t.startswith(article):
            t = t[len(article):].strip()
            break
    return t.replace(" ", "")


def read_overrides(path: Path = FILM_OVERRIDES) -> dict[int, str]:
    """rym_id -> imdb_id ('' means: no IMDb film). Lines: rym_id,imdb_id[,note]."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        rows = [r for r in csv.reader(f) if r and r[0].strip().isdigit()]
    return {int(r[0]): (r[1].strip() if len(r) > 1 and r[1].strip().lower() != "none" else "") for r in rows}


def imdb_index(con: sqlite3.Connection) -> dict[str, list[tuple[str, int | None]]]:
    """Normalised title -> [(imdb_id, year)], over IMDb, original and TMDB titles of films (not TV)."""
    index: dict[str, list] = {}
    rows = con.execute("SELECT imdb_id, year, title, original_title, tmdb_title, tmdb_original_title, kind, tmdb_kind FROM films")
    for imdb_id, year, *titles, kind, tmdb_kind in rows:
        if kind.startswith("TV") or tmdb_kind == "tv":
            continue
        for t in {norm(t) for t in titles if t}:
            index.setdefault(t, []).append((imdb_id, year))
    return index


def candidates(index: dict, title: str, year: int | None, tolerance: int) -> list[str]:
    ids = []
    for imdb_id, imdb_year in index.get(norm(title), []):
        if year is None or imdb_year is None or abs(imdb_year - year) <= tolerance:
            ids.append(imdb_id)
    return list(dict.fromkeys(ids))


def match_all(con: sqlite3.Connection, overrides: dict[int, str]) -> dict[str, int]:
    index = imdb_index(con)
    counts = {"mine": 0, "exact": 0, "loose": 0, "none": 0}
    con.execute("DELETE FROM film_matches")
    for rym_id, title, year in con.execute("SELECT rym_id, title, year FROM rym_films"):
        if rym_id in overrides:
            method, imdb_id, certain = "mine", overrides[rym_id], 1
        else:
            exact = candidates(index, title, year, 0)
            loose = exact or candidates(index, title, year, 1)
            if len(exact) == 1:
                method, imdb_id, certain = "exact", exact[0], 1
            elif loose:
                method, imdb_id, certain = "loose", loose[0], 0
            else:
                method, imdb_id, certain = "none", "", 0
        counts[method] += 1
        con.execute("INSERT INTO film_matches VALUES (?, ?, ?, ?)", (rym_id, imdb_id, method, certain))
    con.commit()
    return counts


def run(con: sqlite3.Connection) -> None:
    counts = match_all(con, read_overrides())
    print(f"RYM films matched to IMDb: {counts['exact']} exact, {counts['loose']} loose (to review),"
          f" {counts['mine']} decided by me, {counts['none']} without a match")
