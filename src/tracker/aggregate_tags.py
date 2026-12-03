"""Genres (Discogs styles per album), countries, release years and top lists, from the scrobbles."""
import sqlite3

import pandas as pd

TOP_STYLES = 8
TOP_N = 10
TOP_COUNTRIES = 8
DECADE_FROM = 1950


def album_style_weights(con: sqlite3.Connection) -> pd.DataFrame:
    """Each album's Discogs styles, each with weight 1 / (number of styles of the album)."""
    styles = pd.read_sql("SELECT artist, album, name AS tag FROM album_styles WHERE kind = 'style'", con)
    if styles.empty:
        return styles
    styles["w"] = 1 / styles.groupby(["artist", "album"])["tag"].transform("count")
    return styles


def tag_plays(df: pd.DataFrame, styles: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Plays spread over each album's styles, grouped by the given columns."""
    plays = df.groupby(by + ["artist", "album"]).size().rename("plays").reset_index()
    merged = plays.merge(styles, on=["artist", "album"])
    merged["tag_plays"] = merged["plays"] * merged["w"]
    return merged.groupby(by + ["tag"])["tag_plays"].sum().reset_index()


def shares(table: pd.DataFrame, by: str, top: list[str]) -> list[dict]:
    """Share of each top style (and 'other') within each group, in percent."""
    out = []
    for key, rows in table.groupby(by):
        total = rows["tag_plays"].sum()
        values = rows.set_index("tag")["tag_plays"]
        row = {by: key if isinstance(key, str) else int(key)}
        row.update({t: round(100 * float(values.get(t, 0)) / total, 1) for t in top})
        row["other"] = round(100 - sum(row[t] for t in top), 1)
        out.append(row)
    return out


def genres(df: pd.DataFrame, styles: pd.DataFrame) -> dict:
    overall = tag_plays(df.assign(all="all"), styles, ["all"])
    top = overall.sort_values("tag_plays", ascending=False)["tag"].head(TOP_STYLES).tolist()
    covered = df.merge(styles[["artist", "album"]].drop_duplicates(), on=["artist", "album"])
    return {"source": "Discogs styles", "top_tags": top,
            "coverage": round(100 * len(covered) / len(df), 1),
            "by_year": shares(tag_plays(df, styles, ["year"]), "year", top),
            "by_part_of_day": shares(tag_plays(df, styles, ["part"]), "part", top),
            "by_season": shares(tag_plays(df, styles, ["season"]), "season", top)}


def countries(df: pd.DataFrame, con: sqlite3.Connection) -> dict | None:
    """Share of plays by the artist's country, overall and per year, and countries first heard per year."""
    known = pd.read_sql("SELECT name AS artist, country FROM artists WHERE country != '' AND country IS NOT NULL", con)
    if known.empty:
        return None
    d = df.merge(known, on="artist")
    overall = d.groupby("country").size().sort_values(ascending=False)
    top = overall.head(TOP_COUNTRIES).index.tolist()
    per_year = d.groupby(["year", "country"]).size().rename("tag_plays").reset_index().rename(columns={"country": "tag"})
    first = d.groupby("country")["year"].min()
    new_by_year = [{"year": int(y), "countries": sorted(first[first == y].index.tolist())} for y in sorted(first.unique())]
    return {"coverage": round(100 * len(d) / len(df), 1), "top": top,
            "overall": [{"country": c, "plays": int(n), "artists": int(d[d["country"] == c]["artist"].nunique())}
                        for c, n in overall.items()],
            "by_year": shares(per_year, "year", top), "new_by_year": new_by_year}


def release_years(df: pd.DataFrame, con: sqlite3.Connection) -> dict | None:
    """How old the music was when played: album release decade per listening year, and the median age."""
    years = pd.read_sql("SELECT artist, album, year AS released FROM discogs_albums WHERE year IS NOT NULL", con)
    if years.empty:
        return None
    d = df.merge(years, on=["artist", "album"])
    d["decade"] = (d["released"] // 10 * 10).clip(lower=DECADE_FROM)
    decades = [int(x) for x in sorted(d["decade"].unique())]
    labels = {dec: (f"{dec}s and earlier" if dec == DECADE_FROM else f"{dec}s") for dec in decades}
    table = d.groupby(["year", "decade"]).size().rename("tag_plays").reset_index()
    table["tag"] = table["decade"].map(labels)
    age = (d["year"] - d["released"]).clip(lower=0)
    median_age = d.assign(age=age).groupby("year")["age"].median()
    return {"coverage": round(100 * len(d) / len(df), 1), "decades": [labels[x] for x in decades],
            "by_year": shares(table, "year", [labels[x] for x in decades]),
            "median_age_by_year": [{"year": int(y), "age": float(a)} for y, a in median_age.items()],
            "median_age_all": float(age.median())}


def top_lists(df: pd.DataFrame, con: sqlite3.Connection) -> dict:
    ref = df["t"].max()
    pictures = dict(con.execute("SELECT name, image_url FROM artists").fetchall())
    covers = {(a, t): c for a, t, c in con.execute("SELECT artist, title, cover_url FROM albums")}
    periods = {"this_month": df[df["ym"] == ref.strftime("%Y-%m")],
               "this_year": df[df["year"] == ref.year],
               "last_5_years": df[df["year"] > ref.year - 5], "all_time": df}
    out = {}
    for name, sub in periods.items():
        artists = sub.groupby("artist").size().nlargest(TOP_N)
        albums = sub[sub["album"] != ""].groupby(["artist", "album"]).size().nlargest(TOP_N)
        out[name] = {
            "artists": [{"artist": a, "plays": int(n), "image": pictures.get(a, "")}
                        for a, n in artists.items()],
            "albums": [{"artist": a, "album": t, "plays": int(n), "cover": covers.get((a, t), "")}
                       for (a, t), n in albums.items()]}
    return out


def build(df: pd.DataFrame, con: sqlite3.Connection) -> dict:
    styles = album_style_weights(con)
    return {"top": top_lists(df, con), "genres": genres(df, styles) if not styles.empty else None,
            "countries": countries(df, con), "release_years": release_years(df, con)}
