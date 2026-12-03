"""Concerts from private/concerts.xlsx, with my scrobbles of each artist before and after."""
from datetime import timedelta
from pathlib import Path

import pandas as pd

from .config import CONCERTS

WINDOW_DAYS = 90


def read(path: Path = CONCERTS) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name="Concerts").dropna(subset=["Artist"])
    df["Date"] = pd.to_datetime(df["Date"]).dt.date
    for col in ["Venue", "City", "Bought", "Went", "Notes"]:
        df[col] = df[col].astype("string").fillna("").str.strip()
    df["Price (CHF)"] = pd.to_numeric(df["Price (CHF)"], errors="coerce")
    return df.sort_values("Date").reset_index(drop=True)


def performers(artist: str) -> list[str]:
    """'Chat Pile, Elders' -> ['chat pile', 'elders']"""
    return [p.strip().lower() for p in artist.split(",") if p.strip()]


def plays_around(scrobbles: pd.DataFrame, names: list[str], day, days: int = WINDOW_DAYS) -> tuple[int, int]:
    """Scrobbles of these artists in the days before and after the concert day (local time)."""
    sel = scrobbles[scrobbles["artist"].str.lower().isin(names)]
    when = sel["t"].dt.date
    before = ((when < day) & (when >= day - timedelta(days=days))).sum()
    after = ((when > day) & (when <= day + timedelta(days=days))).sum()
    return int(before), int(after)


def build(scrobbles: pd.DataFrame, path: Path = CONCERTS) -> dict | None:
    if not path.exists():
        return None
    df = read(path)
    last_day = scrobbles["t"].max().date()
    rows = []
    for _, c in df.iterrows():
        upcoming = c["Date"] > last_day
        # For concerts still ahead in the data: plays in the last days of the data instead.
        before, after = plays_around(scrobbles, performers(c["Artist"]), last_day + timedelta(days=1) if upcoming else c["Date"])
        rows.append({"date": c["Date"].isoformat(), "artist": c["Artist"], "venue": c["Venue"],
                     "city": c["City"], "went": c["Went"], "price": None if pd.isna(c["Price (CHF)"]) else float(c["Price (CHF)"]),
                     "plays_before": before,
                     "plays_after": None if upcoming or c["Date"] + timedelta(days=WINDOW_DAYS) > last_day else after,
                     "ahead_in_data": bool(upcoming),
                     "notes": c["Notes"]})
    paid = df[(df["Bought"] == "Yes") & (df["Went"] != "cancelled")]
    years = sorted({d.year for d in df["Date"]})
    per_year = [{"year": y,
                 "went": int(((df["Went"] == "yes") & (df["Date"].map(lambda d: d.year) == y)).sum()),
                 "spent": round(float(paid[paid["Date"].map(lambda d: d.year) == y]["Price (CHF)"].sum()), 2)}
                for y in years]
    return {"window_days": WINDOW_DAYS, "scrobbles_until": last_day.isoformat(), "list": rows, "per_year": per_year}
