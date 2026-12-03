"""Small clients for MusicBrainz, Wikidata, Discogs and Last.fm (needs a Pro key), with a file cache."""
import hashlib
import json
import time
from pathlib import Path

import requests

from .config import CACHE

# MusicBrainz asks for an application name, version and contact in the User-Agent.
USER_AGENT = "everything-tracker/0.1 ( https://github.com/laurafontanesi/everything-tracker )"
LASTFM_URL = "https://ws.audioscrobbler.com/2.0/"
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_TRIES = 6


class CachedClient:
    """GET JSON with a minimum delay between calls; cached responses are reused."""

    def __init__(self, name: str, min_delay: float, cache_dir: Path = CACHE, refresh: bool = False):
        self.refresh = refresh  # fetch again and overwrite the cached answer
        self.cache_dir = cache_dir / name
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_delay = min_delay
        self.last_call = 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    def _cache_file(self, url: str, params: dict) -> Path:
        key = json.dumps([url, sorted(params.items())], ensure_ascii=False)
        return self.cache_dir / (hashlib.sha1(key.encode()).hexdigest() + ".json")

    def get(self, url: str, params: dict, use_cache: bool = True) -> dict:
        public = {k: v for k, v in params.items() if k != "api_key"}
        cached = self._cache_file(url, public)
        if use_cache and cached.exists() and not self.refresh:
            return json.loads(cached.read_text())
        data = self._fetch(url, params)
        if use_cache:
            cached.write_text(json.dumps(data, ensure_ascii=False))
        return data


    def _fetch(self, url: str, params: dict) -> dict:
        """One GET, retried with growing pauses when the server is busy (e.g. 503)."""
        for attempt in range(MAX_TRIES):
            wait = self.min_delay - (time.time() - self.last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                response = self.session.get(url, params=params, timeout=30)
            except requests.ConnectionError:
                response = None
            self.last_call = time.time()
            if response is not None and response.status_code == 404:
                return {}
            if response is not None and response.status_code not in RETRY_STATUS:
                response.raise_for_status()
                return response.json()
            if attempt < MAX_TRIES - 1:
                retry_after = response.headers.get("Retry-After", "") if response is not None else ""
                time.sleep(float(retry_after) if retry_after.isdigit() else 2 ** attempt * 2)
        if response is None:
            raise requests.ConnectionError(f"No connection to {url}")
        response.raise_for_status()
        return {}


class LastFM:
    def __init__(self, api_key: str, refresh: bool = False):
        self.api_key = api_key
        self.client = CachedClient("lastfm", min_delay=0.25, refresh=refresh)

    def call(self, method: str, use_cache: bool = True, **params) -> dict:
        params = {"method": method, "api_key": self.api_key, "format": "json", **params}
        return self.client.get(LASTFM_URL, params, use_cache=use_cache)

    def recent_tracks(self, user: str, from_uts: int):
        """Yield every scrobble after from_uts, oldest page last (never cached)."""
        page, pages = 1, 1
        while page <= pages:
            data = self.call("user.getrecenttracks", use_cache=False, user=user,
                             limit=200, page=page, extended=0, **{"from": from_uts})
            block = data.get("recenttracks", {})
            pages = int(block.get("@attr", {}).get("totalPages", 0) or 0)
            for item in block.get("track", []):
                if item.get("@attr", {}).get("nowplaying"):
                    continue
                yield item
            page += 1


def lucene(text: str) -> str:
    """Quote a value for a MusicBrainz search query."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


class MusicBrainz:
    """MusicBrainz web service: at most one request per second, a User-Agent is required."""
    URL = "https://musicbrainz.org/ws/2/"
    MIN_SCORE = 90

    def __init__(self, refresh: bool = False):
        self.client = CachedClient("musicbrainz", min_delay=1.1, refresh=refresh)

    def artist(self, mbid: str) -> dict:
        """Genres, tags and links (e.g. Wikidata) of one artist."""
        return self.client.get(self.URL + f"artist/{mbid}", {"inc": "genres+tags+url-rels", "fmt": "json"})

    def find_artist(self, name: str) -> str:
        data = self.client.get(self.URL + "artist", {"query": f"artist:{lucene(name)}", "limit": 1, "fmt": "json"})
        hits = [a for a in data.get("artists", []) if int(a.get("score", 0)) >= self.MIN_SCORE]
        return hits[0]["id"] if hits else ""

    def find_release_group(self, artist: str, album: str) -> str:
        query = f"releasegroup:{lucene(album)} AND artist:{lucene(artist)}"
        data = self.client.get(self.URL + "release-group", {"query": query, "limit": 1, "fmt": "json"})
        hits = [g for g in data.get("release-groups", []) if int(g.get("score", 0)) >= self.MIN_SCORE]
        return hits[0]["id"] if hits else ""


class Wikidata:
    def __init__(self, refresh: bool = False):
        self.client = CachedClient("wikidata", min_delay=0.2, refresh=refresh)

    def image_file(self, qid: str) -> str:
        data = self.client.get("https://www.wikidata.org/w/api.php",
                               {"action": "wbgetentities", "ids": qid, "props": "claims",
                                "format": "json"})
        claims = data.get("entities", {}).get(qid, {}).get("claims", {})
        for claim in claims.get("P18", []):
            value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
            if value:
                return value
        return ""


class Discogs:
    """Discogs database search, with a personal access token (60 requests per minute)."""
    URL = "https://api.discogs.com/database/search"

    def __init__(self, token: str, refresh: bool = False):
        self.client = CachedClient("discogs", min_delay=1.05, refresh=refresh)
        self.client.session.headers["Authorization"] = f"Discogs token={token}"

    def search(self, artist: str, album: str, kind: str = "master") -> list[dict]:
        data = self.client.get(self.URL, {"artist": artist, "release_title": album, "type": kind, "per_page": 5})
        return data.get("results", [])


class TMDB:
    """The Movie Database: find by IMDb ID, details, and where to watch (data from JustWatch)."""
    URL = "https://api.themoviedb.org/3/"

    def __init__(self, api_key: str, refresh: bool = False):
        self.api_key = api_key
        self.client = CachedClient("tmdb", min_delay=0.05, refresh=refresh)

    def get(self, path: str, **params) -> dict:
        return self.client.get(self.URL + path, {"api_key": self.api_key, **params})

    def find(self, imdb_id: str) -> tuple[str, dict]:
        """('movie' | 'tv' | '', record) for an IMDb ID."""
        data = self.get(f"find/{imdb_id}", external_source="imdb_id")
        for kind in ("movie", "tv"):
            if data.get(f"{kind}_results"):
                return kind, data[f"{kind}_results"][0]
        return "", {}

    def providers(self, kind: str, tmdb_id: int, region: str) -> dict:
        """Offers in one region: {'flatrate': [names], 'rent': [...], ...}."""
        data = self.client.get(self.URL + f"{kind}/{tmdb_id}/watch/providers", {"api_key": self.api_key},
                               use_cache=False).get("results", {}).get(region, {})
        return {k: [p.get("provider_name", "") for p in v] for k, v in data.items() if isinstance(v, list)}
