"""Tags, album covers and artist pictures for the most played artists and albums.

Without a Last.fm key (it needs Last.fm Pro): tags from MusicBrainz, covers from the
Cover Art Archive. With a key in private/.env: tags and covers from Last.fm instead.
Artist pictures always come from Wikidata (Wikimedia Commons), via MusicBrainz.
Artists and albums done in an earlier run are skipped; --refresh fetches them all again.
Artists also get their country (ISO code) from MusicBrainz.
Every API response is also cached in private/cache/.
"""
import sqlite3

import requests
from urllib.parse import quote

from .clients import LastFM, MusicBrainz, Wikidata
from .tags import clean_tag, keep_tag

TOP_ARTISTS = 500
TOP_ALBUMS = 800
TAGS_PER_ARTIST = 10
MIN_LASTFM_WEIGHT = 10
CAA = "https://coverartarchive.org"
# Last.fm returns this placeholder (a grey star) instead of real pictures.
LASTFM_PLACEHOLDER = "2a96cbd8b46e442fc41c2b86b821562f"


def top_artists(con: sqlite3.Connection, limit: int, refresh: bool = False) -> list[tuple[str, str]]:
    """The most played artists; without refresh only those not done yet."""
    rows = con.execute(
        "SELECT artist, MAX(artist_mbid) FROM scrobbles WHERE valid = 1"
        " GROUP BY artist ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()
    done = set() if refresh else {a for (a,) in con.execute("SELECT name FROM artists WHERE country IS NOT NULL")}
    return [r for r in rows if r[0] not in done]


def top_albums(con: sqlite3.Connection, limit: int, refresh: bool = False) -> list[tuple[str, str, str]]:
    """The most played albums; without refresh only those not done yet."""
    rows = con.execute(
        "SELECT artist, album, MAX(album_mbid) FROM scrobbles WHERE valid = 1 AND album != ''"
        " GROUP BY artist, album ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()
    done = set() if refresh else set(con.execute("SELECT artist, title FROM albums").fetchall())
    return [r for r in rows if (r[0], r[1]) not in done]


def best_tags(pairs, artist: str, min_weight: float) -> list[tuple[str, float]]:
    """Cleaned tags above min_weight, highest weight first, one entry per tag."""
    tags = {}
    for name, weight in pairs:
        tag = clean_tag(name)
        if weight >= min_weight and keep_tag(tag, artist):
            tags[tag] = max(weight, tags.get(tag, 0))
    return sorted(tags.items(), key=lambda t: -t[1])[:TAGS_PER_ARTIST]


def musicbrainz_tags(data: dict, artist: str) -> list[tuple[str, float]]:
    """Genres and tags of a MusicBrainz artist record, weighted by their vote counts."""
    pairs = [(t.get("name", ""), float(t.get("count", 0))) for t in data.get("genres", []) + data.get("tags", [])]
    return best_tags(pairs, artist, min_weight=1)


def lastfm_tags(lastfm: LastFM, artist: str) -> list[tuple[str, float]]:
    data = lastfm.call("artist.gettoptags", artist=artist, autocorrect=1)
    pairs = [(t.get("name", ""), float(t.get("count", 0))) for t in data.get("toptags", {}).get("tag", [])]
    return best_tags(pairs, artist, MIN_LASTFM_WEIGHT)


def wikidata_picture(data: dict, wd: Wikidata) -> str:
    """Wikimedia Commons picture linked from the artist's Wikidata entry, if any."""
    for rel in data.get("relations", []):
        url = rel.get("url", {}).get("resource", "")
        if "wikidata.org/wiki/" in url:
            filename = wd.image_file(url.rsplit("/", 1)[-1])
            if filename:
                return ("https://commons.wikimedia.org/wiki/Special:FilePath/"
                        + quote(filename.replace(" ", "_")) + "?width=300")
    return ""


def caa_cover(mb: MusicBrainz, artist: str, album: str, release_mbid: str) -> tuple[str, str]:
    """Cover Art Archive URL: by the release ID from the export, else by a release-group search.
    The page hides covers that turn out not to exist."""
    if release_mbid:
        return release_mbid, f"{CAA}/release/{release_mbid}/front-250"
    group = mb.find_release_group(artist, album)
    return "", (f"{CAA}/release-group/{group}/front-250" if group else "")


def lastfm_cover(lastfm: LastFM, artist: str, album: str) -> tuple[str, str]:
    info = lastfm.call("album.getinfo", artist=artist, album=album, autocorrect=1).get("album", {})
    images = {img.get("size"): img.get("#text", "") for img in info.get("image", [])}
    cover = images.get("extralarge") or images.get("large") or ""
    return info.get("mbid", ""), ("" if LASTFM_PLACEHOLDER in cover else cover)


def enrich_artists(con, mb, wd, lastfm=None, limit: int = TOP_ARTISTS, refresh: bool = False) -> None:
    todo = top_artists(con, limit, refresh)
    print(f"  {len(todo)} artists to fetch")
    for i, (artist, mbid) in enumerate(todo, 1):
        try:
            mbid = mbid or mb.find_artist(artist)
            data = mb.artist(mbid) if mbid else {}
            tags, source = (lastfm_tags(lastfm, artist), "lastfm") if lastfm else (musicbrainz_tags(data, artist), "musicbrainz")
            picture = wikidata_picture(data, wd)
            country = data.get("country") or ""
        except requests.RequestException as error:
            print(f"  skipped {artist} (will retry next run): {error}")
            continue
        con.execute("DELETE FROM artist_tags WHERE artist = ? AND source = ?", (artist, source))
        con.executemany("INSERT INTO artist_tags VALUES (?, ?, ?, ?)", [(artist, t, w, source) for t, w in tags])
        con.execute("INSERT OR REPLACE INTO artists (name, mbid, image_url, image_source, country)"
                    " VALUES (?, ?, ?, ?, ?)", (artist, mbid, picture, "wikimedia" if picture else "", country))
        if i % 50 == 0:
            con.commit()
            print(f"  artists: {i}")
    con.commit()


def enrich_albums(con, mb, lastfm=None, limit: int = TOP_ALBUMS, refresh: bool = False) -> None:
    todo = top_albums(con, limit, refresh)
    print(f"  {len(todo)} albums to fetch")
    for i, (artist, album, mbid) in enumerate(todo, 1):
        try:
            mbid, cover = lastfm_cover(lastfm, artist, album) if lastfm else caa_cover(mb, artist, album, mbid)
        except requests.RequestException as error:
            print(f"  skipped {artist} – {album} (will retry next run): {error}")
            continue
        con.execute("INSERT OR REPLACE INTO albums VALUES (?, ?, ?, ?)", (artist, album, mbid, cover))
        if i % 100 == 0:
            con.commit()
            print(f"  albums: {i}")
    con.commit()


def run(con: sqlite3.Connection, env: dict, refresh: bool = False) -> None:
    lastfm = LastFM(env["LASTFM_API_KEY"], refresh) if env.get("LASTFM_API_KEY") else None
    print(f"Tags and covers from {'Last.fm' if lastfm else 'MusicBrainz and the Cover Art Archive'}")
    mb = MusicBrainz(refresh)
    print("Artists (tags, pictures)...")
    enrich_artists(con, mb, Wikidata(refresh), lastfm, refresh=refresh)
    print("Albums (covers)...")
    enrich_albums(con, mb, lastfm, refresh=refresh)
