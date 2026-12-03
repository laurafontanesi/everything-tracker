import json

from tracker import aggregate, aggregate_tags, build_private
from tracker.config import WEB


def load(con):
    return aggregate.load_scrobbles(con, "Europe/Zurich")


def test_broken_timestamps_are_left_out(con):
    assert len(load(con)) == 6


def test_month_and_year_totals_add_up_to_all_scrobbles(con):
    data = aggregate.build(load(con))
    assert sum(m["scrobbles"] for m in data["months"]) == 6
    assert sum(y["scrobbles"] for y in data["years"]) == 6
    assert sum(m["new_artists"] for m in data["months"]) == data["overview"]["artists"] == 3


def test_month_comparison_counts_up_to_the_same_day(con):
    mc = aggregate.month_compare(load(con), load(con)["t"].max())
    by_year = {r["year"]: r for r in mc["years"]}
    assert by_year[2026]["to_same_day"] == 2
    assert by_year[2024]["full"] == 3 and by_year[2024]["to_same_day"] == 3


def test_artist_back_after_two_years_is_listed(con):
    df = load(con)
    # C is new in January 2026; A was last heard in January 2024, two years before.
    disc = aggregate.discovery(df, df["t"].max())
    assert [a["artist"] for a in disc["new_this_month"]] == ["C"]
    assert [a["artist"] for a in disc["back_after_gap"]] == ["A"]


def test_style_shares_add_up_to_100(con):
    con.executemany("INSERT INTO album_styles VALUES (?, ?, 'style', ?)",
                    [("A", "Album A", "Shoegaze"), ("A", "Album A", "Indie Rock"), ("B", "Album B", "Ambient"),
                     ("C", "Album C", "Doom Metal")])
    data = aggregate_tags.build(load(con), con)
    for row in data["genres"]["by_year"]:
        assert abs(sum(v for k, v in row.items() if k != "year") - 100) < 0.5
    # 5 of 6 scrobbles have an album with styles (B's 2024 scrobble has no album).
    assert data["genres"]["coverage"] == round(100 * 5 / 6, 1)


def test_no_styles_means_no_genres_section(con):
    assert aggregate_tags.build(load(con), con)["genres"] is None


def test_private_page_holds_valid_data(con):
    df = load(con)
    html = build_private.render({**aggregate.build(df), **aggregate_tags.build(df, con)}, WEB)
    payload = html.split("const DATA = ", 1)[1].split(";</script>", 1)[0]
    assert json.loads(payload)["overview"]["scrobbles"] == 6
    assert "/*STYLES*/" not in html and "<!--SCRIPTS-->" not in html


def test_countries_shares_and_new_countries(con):
    con.executemany("INSERT INTO artists (name, mbid, image_url, image_source, country) VALUES (?, '', '', '', ?)",
                    [("A", "IS"), ("B", "GB"), ("C", "")])
    data = aggregate_tags.build(load(con), con)["countries"]
    assert data["coverage"] == round(100 * 5 / 6, 1)          # C has no country
    assert data["overall"][0] == {"country": "A" and "IS", "plays": 3, "artists": 1}
    assert data["new_by_year"] == [{"year": 2024, "countries": ["GB", "IS"]}]
    for row in data["by_year"]:
        assert abs(sum(v for k, v in row.items() if k != "year") - 100) < 0.5


def test_release_years_decades_and_median_age(con):
    con.executemany("INSERT INTO discogs_albums VALUES (?, ?, 1, '', ?, '')",
                    [("A", "Album A", 1997), ("B", "Album B", 2024), ("C", "Album C", 1948)])
    data = aggregate_tags.build(load(con), con)["release_years"]
    assert data["decades"] == ["1950s and earlier", "1990s", "2020s"]
    assert data["coverage"] == round(100 * 5 / 6, 1)
    by_year = {r["year"]: r for r in data["median_age_by_year"]}
    assert by_year[2024]["age"] == 27 and by_year[2025]["age"] == 1
