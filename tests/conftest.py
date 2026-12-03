import pandas as pd
import pytest

from tracker import db, ingest_lastfm

# 2024-01-15 10:00 UTC and the following days/years; the last row has a broken 1970 timestamp.
ROWS = [
    ("1705312800", "A", "a1", "Album A", "", "Song 1", ""),
    ("1705316400", "A", "a1", "Album A", "", "Song 2", ""),
    ("1705402800", "B", "", "", "", "Song 3", ""),
    ("1736938800", "B", "", "Album B", "", "Song 3", ""),   # 2025-01-15
    ("1768474800", "C", "", "Album C", "", "Song 4", ""),   # 2026-01-15
    ("1768561200", "A", "a1", "Album A", "", "Song 1", ""),  # 2026-01-16
    ("3", "D", "", "", "", "Song 5", ""),
]


@pytest.fixture
def export_csv(tmp_path):
    path = tmp_path / "scrobbles-test-1.csv"
    df = pd.DataFrame(ROWS, columns=["uts", "artist", "artist_mbid", "album", "album_mbid",
                                     "track", "track_mbid"])
    df.insert(1, "utc_time", "")
    df.to_csv(path, index=False)
    return path


@pytest.fixture
def con(tmp_path, export_csv):
    connection = db.connect(tmp_path / "test.sqlite")
    ingest_lastfm.insert(connection, ingest_lastfm.read_export(export_csv))
    return connection
