"""Paths and settings. All private files live in ../private, next to this repo."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO.parent
PRIVATE = Path(os.environ.get("TRACKER_PRIVATE", PROJECT / "private"))
EXPORTS = PRIVATE / "data_exports"
DB_PATH = Path(os.environ.get("TRACKER_DB", PRIVATE / "tracker.sqlite"))
CACHE = PRIVATE / "cache"
CONCERTS = PRIVATE / "concerts.xlsx"
FILMS = EXPORTS / "films"
IMDB_FULL = FILMS / "All Data Categories"
MOVIES_TO_WATCH = FILMS / "Movies to Watch.xlsx"
FILM_OVERRIDES = PRIVATE / "film_matches.csv"   # my decisions on RYM <-> IMDb pairs; never overwritten
STREAMING = PRIVATE / "streaming.csv"            # my streaming services: provider,group (subscription, free, rent)
OUTPUT_HTML = Path(os.environ.get("TRACKER_OUTPUT", PRIVATE / "everything-tracker.html"))
WEB = REPO / "web" / "private"

# Scrobbles before this time (2001) carry a broken timestamp (Last.fm stores them as 1970).
VALID_FROM_UTS = 1_000_000_000


def load_env(path: Path = PRIVATE / ".env") -> dict:
    """Read KEY=value lines from private/.env; environment variables win."""
    env = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("LASTFM_API_KEY", "LASTFM_USER", "DISCOGS_TOKEN", "TMDB_API_KEY", "TIMEZONE"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    env.setdefault("TIMEZONE", "Europe/Zurich")
    return env
