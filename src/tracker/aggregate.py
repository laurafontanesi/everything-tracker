"""Listening over time: the numbers behind the overview, year, month, rhythm and discovery views."""
import sqlite3

import pandas as pd

YEARS_BACK = 5
REDISCOVERY_GAP_DAYS = 730
PARTS_OF_DAY = [(0, "night"), (6, "morning"), (12, "afternoon"), (18, "evening")]
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


def load_scrobbles(con: sqlite3.Connection, timezone: str) -> pd.DataFrame:
    """Valid scrobbles with local time and the calendar fields the views group by."""
    df = pd.read_sql("SELECT uts, artist, album, track FROM scrobbles WHERE valid = 1", con)
    t = pd.to_datetime(df["uts"], unit="s", utc=True).dt.tz_convert(timezone)
    df = df.assign(t=t, year=t.dt.year, month=t.dt.month, day=t.dt.day, doy=t.dt.day_of_year,
                   weekday=t.dt.day_of_week, hour=t.dt.hour, ym=t.dt.strftime("%Y-%m"))
    df["part"] = pd.cut(df["hour"], [0, 6, 12, 18, 24], right=False,
                        labels=[p for _, p in PARTS_OF_DAY]).astype(str)
    df["season"] = df["month"].map(SEASONS)
    return df.sort_values("uts").reset_index(drop=True)


def first_seen(df: pd.DataFrame) -> pd.Series:
    """Month in which each artist was first scrobbled."""
    return df.groupby("artist")["ym"].min()


def per_month(df: pd.DataFrame) -> list[dict]:
    months = pd.period_range(df["t"].min().strftime("%Y-%m"), df["t"].max().strftime("%Y-%m"), freq="M")
    counts = df.groupby("ym").size()
    new = first_seen(df).value_counts()
    return [{"ym": str(m), "scrobbles": int(counts.get(str(m), 0)), "new_artists": int(new.get(str(m), 0))}
            for m in months]


def per_year(df: pd.DataFrame) -> list[dict]:
    new = first_seen(df).str[:4].astype(int).value_counts()
    g = df.groupby("year")
    return [{"year": int(y), "scrobbles": int(len(rows)), "artists": int(rows["artist"].nunique()),
             "new_artists": int(new.get(y, 0))} for y, rows in g]


def year_cumulative(df: pd.DataFrame, ref: pd.Timestamp) -> dict:
    """Cumulative scrobbles by week of the year, this year against earlier years."""
    week = ((df["doy"] - 1) // 7 + 1).clip(upper=52)
    weekly = df.assign(week=week).groupby(["year", "week"]).size().unstack(fill_value=0)
    weekly = weekly.reindex(columns=range(1, 53), fill_value=0).cumsum(axis=1)
    complete = [y for y in weekly.index if y < ref.year and y > df["year"].min()]
    ref_week = min((ref.day_of_year - 1) // 7 + 1, 52)
    years = {int(y): weekly.loc[y].tolist() for y in weekly.index if y >= ref.year - YEARS_BACK}
    years[ref.year] = years[ref.year][:ref_week]
    mean = weekly.loc[complete].mean().round(1).tolist() if complete else []
    return {"current": int(ref.year), "years": years, "mean_complete_years": mean,
            "complete_years": [int(y) for y in complete]}


def month_compare(df: pd.DataFrame, ref: pd.Timestamp) -> dict:
    """This month against the same month of earlier years, in full and up to the same day."""
    same = df[df["month"] == ref.month]
    rows = []
    for year in range(ref.year - YEARS_BACK, ref.year + 1):
        sel = same[same["year"] == year]
        rows.append({"year": year, "full": int(len(sel)),
                     "to_same_day": int((sel["day"] <= ref.day).sum())})
    daily = same.groupby(["year", "day"]).size().unstack(fill_value=0)
    daily = daily.reindex(columns=range(1, 32), fill_value=0).cumsum(axis=1)
    past = [y for y in range(ref.year - YEARS_BACK, ref.year) if y in daily.index]
    return {"month": int(ref.month), "day": int(ref.day), "years": rows,
            "current_daily": daily.loc[ref.year].tolist()[:ref.day] if ref.year in daily.index else [],
            "mean_daily_past": daily.loc[past].mean().round(1).tolist() if past else []}


def rhythm(df: pd.DataFrame, ref: pd.Timestamp) -> dict:
    """Weekday x hour counts (all time and last 12 months) and the month-of-year profile."""
    def grid(sub):
        g = sub.groupby(["weekday", "hour"]).size().reindex(
            pd.MultiIndex.from_product([range(7), range(24)]), fill_value=0)
        return g.values.reshape(7, 24).tolist()
    last_year = df[df["t"] > ref - pd.Timedelta(days=365)]
    full_years = df[(df["year"] > df["year"].min()) & (df["year"] < ref.year)]
    by_month = full_years.groupby(["year", "month"]).size().unstack(fill_value=0)
    recent = by_month[by_month.index >= ref.year - YEARS_BACK]
    return {"week_all": grid(df), "week_last_year": grid(last_year),
            "month_profile_all": by_month.mean().round(1).tolist(),
            "month_profile_recent": recent.mean().round(1).tolist(),
            "month_this_year": [int(x) for x in df[df["year"] == ref.year].groupby("month").size()
                                .reindex(range(1, ref.month + 1), fill_value=0)]}


def discovery(df: pd.DataFrame, ref: pd.Timestamp, limit: int = 30) -> dict:
    this_month = df[df["ym"] == ref.strftime("%Y-%m")]
    seen = first_seen(df)
    new = seen[seen == ref.strftime("%Y-%m")].index
    plays = this_month.groupby("artist").size()
    new_list = plays[plays.index.isin(new)].sort_values(ascending=False).head(limit)
    before = df[df["t"] < this_month["t"].min()].groupby("artist")["t"].max()
    gaps = (this_month.groupby("artist")["t"].min() - before.reindex(plays.index)).dt.days
    back = gaps[gaps >= REDISCOVERY_GAP_DAYS].sort_values(ascending=False).head(limit)
    return {"new_this_month": [{"artist": a, "plays": int(n)} for a, n in new_list.items()],
            "back_after_gap": [{"artist": a, "gap_years": round(d / 365.25, 1), "plays": int(plays[a])}
                               for a, d in back.items()]}


def overview(df: pd.DataFrame, ref: pd.Timestamp, months: list[dict]) -> dict:
    past_same_period = [((df["year"] == y) & (df["doy"] <= ref.day_of_year)).sum()
                        for y in range(ref.year - YEARS_BACK, ref.year)]
    recent_new = [m["new_artists"] for m in months[-13:-1]]
    return {"scrobbles": int(len(df)), "artists": int(df["artist"].nunique()),
            "albums": int(df[df["album"] != ""].groupby(["artist", "album"]).ngroups),
            "tracks": int(df.groupby(["artist", "track"]).ngroups),
            "first": df["t"].min().isoformat(), "last": ref.isoformat(),
            "this_year": int(((df["year"] == ref.year)).sum()),
            "this_year_past_mean": round(float(pd.Series(past_same_period).mean()), 0),
            "new_artists_this_month": months[-1]["new_artists"],
            "new_artists_past_12_mean": round(float(pd.Series(recent_new).mean()), 1)}


def build(df: pd.DataFrame) -> dict:
    ref = df["t"].max()
    months = per_month(df)
    return {"overview": overview(df, ref, months), "months": months, "years": per_year(df),
            "year_cumulative": year_cumulative(df, ref), "month_compare": month_compare(df, ref),
            "rhythm": rhythm(df, ref), "discovery": discovery(df, ref)}
