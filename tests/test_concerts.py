import datetime as dt

import pandas as pd

from tracker import aggregate, concerts

COLUMNS = ["Date", "Artist", "Venue", "City", "Price (CHF)", "Bought", "With", "Went", "Notes"]


def write_concerts(path):
    rows = [
        [dt.date(2025, 1, 1), "B", "Moods", "Zürich", 30.0, "Yes", "", "yes", ""],
        [dt.date(2026, 1, 10), "A, C", "Fri-son", "Fribourg", 40.0, "Yes", "", "yes", ""],
        [dt.date(2026, 1, 12), "D", "Plaza", "Zürich", 50.0, "Yes", "", "cancelled", ""],
        [dt.date(2026, 3, 1), "A", "Moods", "Zürich", None, "", "", "upcoming", ""],
    ]
    pd.DataFrame(rows, columns=COLUMNS).to_excel(path, sheet_name="Concerts", index=False)


def test_plays_before_and_after_each_concert(con, tmp_path):
    path = tmp_path / "concerts.xlsx"
    write_concerts(path)
    data = concerts.build(aggregate.load_scrobbles(con, "Europe/Zurich"), path)
    b, ac = data["list"][0], data["list"][1]
    assert (b["plays_before"], b["plays_after"]) == (0, 1)   # B heard on 15 Jan 2025
    # A and C are both counted; the 90 days after 10 Jan 2026 are not over in the data, so no "after".
    assert (ac["plays_before"], ac["plays_after"]) == (0, None)


def test_concert_after_the_data_counts_the_last_days_of_data(con, tmp_path):
    path = tmp_path / "concerts.xlsx"
    write_concerts(path)
    later = concerts.build(aggregate.load_scrobbles(con, "Europe/Zurich"), path)["list"][3]
    # A was heard on 16 Jan 2026, the last day of the data.
    assert (later["plays_before"], later["plays_after"], later["ahead_in_data"]) == (1, None, True)


def test_spend_leaves_out_cancelled_tickets(con, tmp_path):
    path = tmp_path / "concerts.xlsx"
    write_concerts(path)
    data = concerts.build(aggregate.load_scrobbles(con, "Europe/Zurich"), path)
    assert data["per_year"] == [{"year": 2025, "went": 1, "spent": 30.0}, {"year": 2026, "went": 1, "spent": 40.0}]


def test_no_concerts_file_means_no_section(con, tmp_path):
    assert concerts.build(aggregate.load_scrobbles(con, "Europe/Zurich"), tmp_path / "missing.xlsx") is None
