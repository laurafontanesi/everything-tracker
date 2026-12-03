import requests

from tracker import aggregate, aggregate_tags, styles

RESULTS = {
    ("A", "Album A", "master"): [{"id": 1, "title": "Someone Else - Album A", "genre": ["Pop"], "style": ["Ballad"]},
                                 {"id": 2, "title": "A* - Album A (Deluxe)", "genre": ["Rock"], "year": "1991", "country": "UK",
                                  "style": ["Shoegaze", "Indie Rock", "Shoegaze"]}],
    ("B", "Album B", "master"): [],
    ("B", "Album B", "release"): [{"id": 3, "title": "B (2) - Album B", "genre": ["Electronic"], "style": ["Ambient"]}],
}


class FakeDiscogs:
    def __init__(self):
        self.calls = []

    def search(self, artist, album, kind="master"):
        self.calls.append((artist, album, kind))
        if artist == "C":
            raise requests.HTTPError("503")
        return RESULTS.get((artist, album, kind), [])


def test_names_are_compared_loosely():
    assert styles.norm("Sigur Rós (2)*") == styles.norm("sigur ros")
    assert styles.same("Album A (Deluxe Edition)", "Album A")
    assert not styles.same("", "Album A")


def test_match_needs_both_artist_and_album():
    match = styles.best_match(RESULTS[("A", "Album A", "master")], "A", "Album A")
    assert match["id"] == 2


def test_release_is_tried_when_there_is_no_master():
    assert styles.lookup(FakeDiscogs(), "B", "Album B")["id"] == 3


def test_enrich_saves_styles_skips_failures_and_does_not_repeat(con):
    styles.enrich_styles(con, FakeDiscogs())
    saved = con.execute("SELECT artist, kind, name FROM album_styles ORDER BY artist, kind, name").fetchall()
    assert saved == [("A", "genre", "Rock"), ("A", "style", "Indie Rock"), ("A", "style", "Shoegaze"),
                     ("B", "genre", "Electronic"), ("B", "style", "Ambient")]
    assert con.execute("SELECT year, country FROM discogs_albums WHERE artist = 'A'").fetchone() == (1991, "UK")
    # C failed (busy server): not marked as done, so it is tried again; A and B are not.
    again = FakeDiscogs()
    styles.enrich_styles(con, again)
    assert {c[0] for c in again.calls} == {"C"}


def test_genres_section_uses_album_styles(con):
    styles.enrich_styles(con, FakeDiscogs())
    data = aggregate_tags.build(aggregate.load_scrobbles(con, "Europe/Zurich"), con)
    assert set(data["genres"]["top_tags"]) == {"Shoegaze", "Indie Rock", "Ambient"}
