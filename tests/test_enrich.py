import requests

from tracker import enrich

ARTIST_RECORD = {
    "genres": [{"name": "Shoegaze", "count": 4}, {"name": "dream pop", "count": 2}],
    "tags": [{"name": "shoegaze", "count": 6}, {"name": "seen live", "count": 9}, {"name": "A", "count": 3}],
    "relations": [{"url": {"resource": "https://www.wikidata.org/wiki/Q42"}}],
    "country": "IS",
}


class FakeMB:
    def __init__(self):
        self.calls = []

    def artist(self, mbid):
        self.calls.append(("artist", mbid))
        return ARTIST_RECORD

    def find_artist(self, name):
        self.calls.append(("find_artist", name))
        return "found-" + name

    def find_release_group(self, artist, album):
        self.calls.append(("find_release_group", artist, album))
        return "rg-1" if album == "Album B" else ""


class FakeWD:
    def image_file(self, qid):
        return "Band live 2010.jpg" if qid == "Q42" else ""


def test_musicbrainz_tags_are_cleaned_merged_and_ranked():
    # "seen live" and the artist's own name are dropped; genre and tag "shoegaze" merge (highest count).
    assert enrich.musicbrainz_tags(ARTIST_RECORD, "A") == [("shoegaze", 6.0), ("dream pop", 2.0)]


def test_picture_comes_from_wikidata():
    url = enrich.wikidata_picture(ARTIST_RECORD, FakeWD())
    assert url == "https://commons.wikimedia.org/wiki/Special:FilePath/Band_live_2010.jpg?width=300"


def test_cover_uses_release_id_first_then_search():
    mb = FakeMB()
    assert enrich.caa_cover(mb, "A", "Album A", "rel-1") == ("rel-1", f"{enrich.CAA}/release/rel-1/front-250")
    assert mb.calls == []
    assert enrich.caa_cover(mb, "B", "Album B", "")[1] == f"{enrich.CAA}/release-group/rg-1/front-250"
    assert enrich.caa_cover(mb, "C", "Album C", "")[1] == ""


def test_enrich_without_lastfm_fills_tags_pictures_and_covers(con):
    mb = FakeMB()
    enrich.enrich_artists(con, mb, FakeWD())
    enrich.enrich_albums(con, mb)
    # Artist A has an ID in the export; B, C are looked up by name.
    assert ("find_artist", "A") not in mb.calls and ("find_artist", "B") in mb.calls
    assert con.execute("SELECT COUNT(DISTINCT artist) FROM artist_tags WHERE source = 'musicbrainz'").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM albums WHERE cover_url != ''").fetchone()[0] == 1


def test_running_enrich_twice_keeps_one_set_of_tags(con):
    counts = []
    for _ in range(2):
        enrich.enrich_artists(con, FakeMB(), FakeWD())
        counts.append(con.execute("SELECT COUNT(*) FROM artist_tags").fetchone()[0])
    assert counts[0] == counts[1] == 8  # A: 2 tags (its own name is dropped), B and C: 3 each


def test_an_artist_that_fails_is_skipped_not_fatal(con):
    class FailingMB(FakeMB):
        def artist(self, mbid):
            if mbid == "a1":
                raise requests.HTTPError("503")
            return super().artist(mbid)

    enrich.enrich_artists(con, FailingMB(), FakeWD())
    done = {a for (a,) in con.execute("SELECT name FROM artists")}
    assert done == {"B", "C"}


def test_second_run_skips_what_is_done_and_refresh_redoes_it(con):
    enrich.enrich_artists(con, FakeMB(), FakeWD())
    enrich.enrich_albums(con, FakeMB())
    again = FakeMB()
    enrich.enrich_artists(con, again, FakeWD())
    enrich.enrich_albums(con, again)
    assert again.calls == []
    refreshed = FakeMB()
    enrich.enrich_artists(con, refreshed, FakeWD(), refresh=True)
    assert ("artist", "a1") in refreshed.calls


def test_default_run_leaves_out_enrich():
    from tracker.__main__ import parse
    assert parse([]) == (["ingest", "build"], False)
    assert parse(["enrich", "--refresh"]) == (["ingest", "enrich"], True)
    assert parse(["enrich", "build"]) == (["ingest", "enrich", "build"], False)


def test_artists_get_their_country_and_older_rows_are_redone(con):
    enrich.enrich_artists(con, FakeMB(), FakeWD())
    assert set(con.execute("SELECT country FROM artists")) == {("IS",)}
    con.execute("UPDATE artists SET country = NULL WHERE name = 'B'")  # as after the upgrade
    again = FakeMB()
    enrich.enrich_artists(con, again, FakeWD())
    assert {c[1] for c in again.calls if c[0] == "find_artist"} == {"B"}


def test_older_database_gets_the_new_columns(tmp_path):
    import sqlite3
    from tracker import db
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE artists (name TEXT PRIMARY KEY, mbid TEXT, image_url TEXT, image_source TEXT)")
    old.execute("INSERT INTO artists VALUES ('A', '', '', '')")
    old.execute("CREATE TABLE discogs_albums (artist TEXT, album TEXT, discogs_id INTEGER, discogs_title TEXT,"
                " PRIMARY KEY (artist, album))")
    old.commit()
    old.close()
    con = db.connect(path)
    assert con.execute("SELECT name, country FROM artists").fetchall() == [("A", None)]
    con.execute("INSERT INTO discogs_albums VALUES ('A', 'X', 1, 'A - X', 1991, 'UK')")  # same order as styles.save
