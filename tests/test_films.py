import json

import pandas as pd
import pytest

from tracker import db, film_match, films, tmdb

RATINGS_COLUMNS = ["Const", "Your Rating", "Date Rated", "Title", "Original Title", "URL", "Title Type", "IMDb Rating",
                   "Runtime (mins)", "Year", "Genres", "Num Votes", "Release Date", "Directors"]


@pytest.fixture
def film_folder(tmp_path):
    folder = tmp_path / "films"
    full = folder / "All Data Categories"
    (full / "IMDbRatings.UserRatingsData").mkdir(parents=True)
    (full / "IMDb.List").mkdir()
    rows = [["tt0000001", "9", "2026-11-14", "La Strada", "La strada", "", "Movie", "8.0", "108", "1954", "Drama", "1", "", "Federico Fellini"],
            ["tt0000002", "10", "2024-01-01", "Oldboy", "올드보이", "", "Movie", "8.4", "120", "2003", "Drama", "1", "", "Park Chan-wook"],
            ["tt0000003", "7", "2024-01-02", "The Office", "The Office", "", "TV Series", "8.9", "22", "2005", "Comedy", "1", "", ""],
            ["tt0000004", "6", "2024-01-03", "Jane Eyre", "Jane Eyre", "", "Movie", "7.3", "120", "2011", "Drama", "1", "", ""],
            ["tt0000005", "6", "2024-01-04", "Jane Eyre", "Jane Eyre", "", "Movie", "7.3", "120", "1996", "Drama", "1", "", ""]]
    pd.DataFrame(rows, columns=RATINGS_COLUMNS).to_csv(folder / "0c9d-export.csv", index=False)
    pd.DataFrame([["tt0000001", "9", "2026-11-14T22:20:36Z"], ["tt0000009", "8", "2026-12-02T10:00:00Z"]],
                 columns=["Title ID", "Rating", "Last Modified Date"]).to_csv(
        full / "IMDbRatings.UserRatingsData" / "IMDbRatings.UserRatings.csv", index=False)
    (full / "IMDb.List" / "IMDb.List.json").write_text(json.dumps({"Lists": [
        {"List Class": "WATCHLIST", "Items": [{"Entity Identifier": "tt0000007", "Creation Date": "2026-12-01T14:38:22.000Z"},
                                               {"Entity Identifier": "tt0000008", "Creation Date": "2026-10-01T00:00:00.000Z"}]}]}))
    pd.DataFrame([["Digger", "", 2026, "https://www.imdb.com/title/tt0000008/", "MUBI", "", ""],
                  ["Seen", "", 2026, "https://www.imdb.com/title/tt0000010/", "", "x", ""],
                  ["New one", "", 2026, "https://www.imdb.com/title/tt0000011/", "Rent on YT", "", ""]],
                 columns=["Movie", "Director", "Year", "IMDB link", "Where to watch", "Watched", "Rewatch?"]).to_excel(
        folder / "Movies to Watch.xlsx", index=False)
    pd.DataFrame([["170", "올드보이", "2003/11/21", "2011/08/14", "10", "n"],
                  ["59247", "Jane Eyre", "2011/03/09", "2011/12/29", "6", "n"],
                  ["1114", "21 Grams", "2003/09/05", "2011/12/29", "8", "n"],
                  ["4", "Sid &amp; Nancy", "1986/01/01", "2011/12/29", "7", "n"],
                  ["2", "Strada, La", "1954/09/06", "2011/12/29", "0", "n"],
                  ["3", "Jane Eyre", "1997/01/01", "2011/12/29", "5", "n"]],
                 columns=["Film_ID", "Title", "Release_Date", "Catalog_Date", "Rating", "Ownership"]).to_csv(
        folder / "export_film_catalog.txt", index=False)
    return folder


@pytest.fixture
def fcon(tmp_path, film_folder):
    con = db.connect(tmp_path / "f.sqlite")
    films.load_imdb(con, film_folder, film_folder / "All Data Categories")
    films.load_movies_to_watch(con, film_folder / "Movies to Watch.xlsx")
    films.load_rym(con, film_folder)
    return con


def test_imdb_titles_ratings_and_watchlist_are_loaded(fcon):
    assert fcon.execute("SELECT COUNT(*) FROM imdb_ratings").fetchone()[0] == 6     # 5 from the export + 1 newer
    assert fcon.execute("SELECT title FROM films WHERE imdb_id = 'tt0000009'").fetchone() == ("",)
    wl = dict(fcon.execute("SELECT imdb_id, sources FROM watchlist"))
    assert wl == {"tt0000007": "imdb", "tt0000008": "imdb,xlsx", "tt0000011": "xlsx"}   # tt0000010 is marked watched
    assert fcon.execute("SELECT note FROM watchlist WHERE imdb_id = 'tt0000011'").fetchone() == ("Rent on YT",)


def test_loading_twice_changes_nothing(fcon, film_folder):
    films.load_imdb(fcon, film_folder, film_folder / "All Data Categories")
    films.load_movies_to_watch(fcon, film_folder / "Movies to Watch.xlsx")
    assert fcon.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] == 3
    assert fcon.execute("SELECT sources FROM watchlist WHERE imdb_id = 'tt0000008'").fetchone() == ("imdb,xlsx",)


def test_rym_zero_rating_means_unrated_and_entities_are_decoded(fcon):
    assert fcon.execute("SELECT rating FROM rym_films WHERE rym_id = 2").fetchone() == (None,)
    assert fcon.execute("SELECT title FROM rym_films WHERE rym_id = 4").fetchone() == ("Sid & Nancy",)


def test_titles_are_normalised():
    assert film_match.norm("The Strada") == film_match.norm("Strada") == "strada"
    assert film_match.norm("Amélie & Co.") == "amelieandco"
    assert film_match.norm("Strada, La") == "strada"


def test_matching_exact_loose_none_and_tv_excluded(fcon):
    counts = film_match.match_all(fcon, {})
    m = {r: (i, meth, c) for r, i, meth, c in fcon.execute("SELECT * FROM film_matches")}
    assert m[170] == ("tt0000002", "exact", 1)        # original title in Korean
    assert m[59247] == ("tt0000004", "exact", 1)      # same title twice on IMDb, the year decides
    assert m[3] == ("tt0000005", "loose", 0)          # 1997 vs 1996
    assert m[1114] == ("", "none", 0)
    assert m[2] == ("tt0000001", "exact", 1)          # "Strada, La" reads as "La Strada"
    assert counts == {"mine": 0, "exact": 3, "loose": 1, "none": 2}


def test_my_decisions_win(fcon, tmp_path):
    path = tmp_path / "film_matches.csv"
    path.write_text("rym_id,imdb_id,note\n2,tt0000001,La Strada\n1114,none,not on IMDb list\n")
    film_match.match_all(fcon, film_match.read_overrides(path))
    assert fcon.execute("SELECT imdb_id, method FROM film_matches WHERE rym_id = 2").fetchone() == ("tt0000001", "mine")
    assert fcon.execute("SELECT imdb_id, certain FROM film_matches WHERE rym_id = 1114").fetchone() == ("", 1)


class FakeTMDB:
    def __init__(self):
        self.calls = []

    def find(self, imdb_id):
        self.calls.append(("find", imdb_id))
        if imdb_id == "tt0000009":
            return "movie", {"id": 99, "title": "Witches", "original_title": "Witches", "release_date": "2024-11-22", "poster_path": "/w.jpg"}
        if imdb_id == "tt0000003":
            return "tv", {"id": 3, "name": "The Office", "original_name": "The Office", "first_air_date": "2005-03-24"}
        return "", {}

    def providers(self, kind, tmdb_id, region):
        self.calls.append(("providers", tmdb_id))
        return {"flatrate": ["MUBI"], "rent": ["Apple TV", "Apple TV"]}


def test_tmdb_fills_missing_titles_and_offers_once(fcon):
    fake = FakeTMDB()
    tmdb.look_up_films(fcon, fake)
    row = fcon.execute("SELECT title, year, tmdb_kind, poster FROM films WHERE imdb_id = 'tt0000009'").fetchone()
    assert row == ("Witches", 2024, "movie", tmdb.POSTER + "/w.jpg")
    assert fcon.execute("SELECT tmdb_id FROM films WHERE imdb_id = 'tt0000001'").fetchone() == (0,)   # not on TMDB: not retried
    fcon.execute("UPDATE films SET tmdb_id = 5, tmdb_kind = 'movie' WHERE imdb_id = 'tt0000007'")
    tmdb.check_offers(fcon, fake)
    offers = fcon.execute("SELECT kind, provider FROM watch_offers WHERE imdb_id = 'tt0000007' ORDER BY kind").fetchall()
    assert offers == [("flatrate", "MUBI"), ("rent", "Apple TV")]
    again = FakeTMDB()
    tmdb.look_up_films(fcon, again)
    tmdb.check_offers(fcon, again)
    assert again.calls == []


from tracker import film_stats  # noqa: E402


def test_watchlist_groups_by_my_services(fcon):
    for imdb_id, tmdb_id in [("tt0000007", 7), ("tt0000008", 8), ("tt0000011", 11)]:
        fcon.execute("UPDATE films SET tmdb_id = ?, tmdb_kind = 'movie', tmdb_title = ? WHERE imdb_id = ?", (tmdb_id, imdb_id, imdb_id))
    fcon.executemany("INSERT INTO watch_offers VALUES (?, ?, ?, '2026-12-03')",
                     [("tt0000007", "flatrate", "MUBI"), ("tt0000007", "rent", "Apple TV Store"),
                      ("tt0000008", "rent", "Cinu"), ("tt0000011", "none", "")])
    services = {"MUBI": "subscription", "Cinu": "rent"}
    w = film_stats.watchlist(fcon, services)
    groups = {f["imdb_id"]: f["group"] for f in w["items"]}
    assert groups == {"tt0000007": "mine", "tt0000008": "rent", "tt0000011": "none"}
    assert w["counts"]["mine"] == 1 and w["checked_on"] == "2026-12-03"
    assert film_stats.group_of([{"provider": "Netflix", "kind": "flatrate"}], services, True) == "elsewhere"
    assert film_stats.group_of([], services, False) == "unknown"


def test_rated_films_leave_the_watchlist(fcon):
    fcon.execute("INSERT INTO imdb_ratings VALUES ('tt0000007', 8, '2026-12-03')")
    assert "tt0000007" not in {f["imdb_id"] for f in film_stats.watchlist(fcon, {})["items"]}


def test_rating_stats_and_agreement(fcon):
    film_match.match_all(fcon, {})
    r = film_stats.ratings(fcon)
    # 6 IMDb ratings: The Office is TV; tt0000009 (no details yet) counts as a film.
    assert (r["films"], r["tv"]) == (5, 1)
    assert sum(d["films"] for d in r["distribution"]) == 5
    a = film_stats.agreement(fcon)
    # Pairs with a RYM rating: Oldboy 10/10, Jane Eyre 2011 6/6, Jane Eyre 1996 5/6 (loose); La Strada is unrated on RYM.
    assert (a["pairs"], a["same"], a["one"], a["more"]) == (3, 2, 1, 0)
