"""SQLite database: schema and connection."""
import sqlite3
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS scrobbles (
    uts INTEGER NOT NULL,          -- Unix time, UTC
    artist TEXT NOT NULL,
    artist_mbid TEXT NOT NULL DEFAULT '',
    album TEXT NOT NULL DEFAULT '',
    album_mbid TEXT NOT NULL DEFAULT '',
    track TEXT NOT NULL,
    track_mbid TEXT NOT NULL DEFAULT '',
    valid INTEGER NOT NULL,        -- 0 when the timestamp is broken (1970)
    PRIMARY KEY (uts, artist, album, track)
);
CREATE TABLE IF NOT EXISTS artists (
    name TEXT PRIMARY KEY,
    mbid TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    image_source TEXT NOT NULL DEFAULT '',
    country TEXT                   -- ISO code from MusicBrainz ('' if unknown, NULL if not looked up yet)
);
CREATE TABLE IF NOT EXISTS albums (
    artist TEXT NOT NULL,
    title TEXT NOT NULL,
    mbid TEXT NOT NULL DEFAULT '',
    cover_url TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (artist, title)
);
CREATE TABLE IF NOT EXISTS discogs_albums (
    artist TEXT NOT NULL,
    album TEXT NOT NULL,
    discogs_id INTEGER,           -- NULL when no match was found
    discogs_title TEXT NOT NULL DEFAULT '',
    year INTEGER,
    country TEXT NOT NULL DEFAULT '',  -- country of the release on Discogs, not of the artist
    PRIMARY KEY (artist, album)
);
CREATE TABLE IF NOT EXISTS album_styles (
    artist TEXT NOT NULL,
    album TEXT NOT NULL,
    kind TEXT NOT NULL,           -- 'genre' (broad, e.g. Jazz) or 'style' (fine, e.g. Fusion)
    name TEXT NOT NULL,
    PRIMARY KEY (artist, album, kind, name)
);
CREATE TABLE IF NOT EXISTS films (
    imdb_id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    original_title TEXT NOT NULL DEFAULT '',
    year INTEGER,
    kind TEXT NOT NULL DEFAULT '',      -- Movie, TV Series, ... as IMDb names them
    genres TEXT NOT NULL DEFAULT '',    -- comma-separated
    directors TEXT NOT NULL DEFAULT '',
    runtime INTEGER,
    imdb_rating REAL,
    tmdb_id INTEGER,                    -- NULL until looked up; 0 when TMDB has no entry
    tmdb_kind TEXT NOT NULL DEFAULT '', -- movie or tv
    tmdb_title TEXT NOT NULL DEFAULT '',
    tmdb_original_title TEXT NOT NULL DEFAULT '',
    release_date TEXT NOT NULL DEFAULT '',
    poster TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS imdb_ratings (
    imdb_id TEXT PRIMARY KEY,
    rating INTEGER NOT NULL,
    rated_on TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rym_films (
    rym_id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    year INTEGER,
    catalog_date TEXT NOT NULL DEFAULT '',
    rating INTEGER                      -- 1-10 (half stars x2); NULL when unrated
);
CREATE TABLE IF NOT EXISTS film_matches (
    rym_id INTEGER PRIMARY KEY,
    imdb_id TEXT NOT NULL DEFAULT '',   -- '' when no IMDb film matches
    method TEXT NOT NULL,               -- exact, loose, mine (from film_matches.csv)
    certain INTEGER NOT NULL            -- 1 exact or mine, 0 to review
);
CREATE TABLE IF NOT EXISTS watchlist (
    imdb_id TEXT PRIMARY KEY,
    sources TEXT NOT NULL,              -- imdb, xlsx or both
    added_on TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''       -- from the xlsx, e.g. "Rent on YT"
);
CREATE TABLE IF NOT EXISTS watch_offers (
    imdb_id TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- flatrate, free, ads, rent, buy
    provider TEXT NOT NULL,
    checked_on TEXT NOT NULL,
    PRIMARY KEY (imdb_id, kind, provider)
);
CREATE TABLE IF NOT EXISTS artist_tags (
    artist TEXT NOT NULL,
    tag TEXT NOT NULL,
    weight REAL NOT NULL,          -- Last.fm tag count, 0-100
    source TEXT NOT NULL,
    PRIMARY KEY (artist, tag, source)
);
"""


# Columns added after the first version: (table, column, type).
ADDED_COLUMNS = [("artists", "country", "TEXT"), ("discogs_albums", "year", "INTEGER"),
                 ("discogs_albums", "country", "TEXT NOT NULL DEFAULT ''")]


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for table, column, kind in ADDED_COLUMNS:
        if column not in {row[1] for row in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
    return con
