from tracker import ingest_lastfm


def test_empty_fields_stay_empty_and_1970_is_flagged(export_csv):
    df = ingest_lastfm.read_export(export_csv)
    assert df["album"].isna().sum() == 0
    assert (df["album"] == "").sum() == 2
    assert df["valid"].tolist() == [1, 1, 1, 1, 1, 1, 0]


def test_reading_the_same_export_twice_adds_nothing(con, export_csv):
    assert ingest_lastfm.insert(con, ingest_lastfm.read_export(export_csv)) == 0
    assert con.execute("SELECT COUNT(*) FROM scrobbles").fetchone()[0] == 7


def test_api_item_becomes_a_row():
    item = {"date": {"uts": "1700000000"}, "artist": {"#text": "X", "mbid": "m"},
            "album": {"#text": "Y", "mbid": ""}, "name": "Z", "mbid": ""}
    assert ingest_lastfm.api_item_to_row(item) == {
        "uts": 1700000000, "artist": "X", "artist_mbid": "m", "album": "Y",
        "album_mbid": "", "track": "Z", "track_mbid": ""}
