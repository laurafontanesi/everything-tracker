"""Run the pipeline.

    python -m tracker                    ingest + build (seconds): scrobbles, films, matching, page
    python -m tracker enrich build       ingest, then fetch covers, pictures, Discogs styles, TMDB details
                                         and where to watch for what is new, then build
    python -m tracker enrich --refresh   fetch everything again
"""
import sys

from . import (aggregate, aggregate_tags, build_private, concerts, enrich, film_match, film_stats, films, ingest_lastfm,
               styles, tmdb)
from .config import load_env
from .db import connect

STEPS = ["ingest", "enrich", "build"]
DEFAULT_STEPS = ["ingest", "build"]


def parse(argv: list[str]) -> tuple[list[str], bool]:
    refresh = "--refresh" in argv
    steps = [a for a in argv if a != "--refresh"] or DEFAULT_STEPS
    unknown = set(steps) - set(STEPS)
    if unknown:
        sys.exit(f"Unknown step(s): {', '.join(sorted(unknown))}. Use: {', '.join(STEPS)} [--refresh]")
    if "enrich" in steps and "ingest" not in steps:
        steps = ["ingest"] + steps          # enrich looks up what the exports contain, so read them first
    return steps, refresh


def main(argv: list[str]) -> None:
    steps, refresh = parse(argv)
    env = load_env()
    con = connect()
    if "ingest" in steps:
        ingest_lastfm.run(con, env)
        films.run(con)
    if "enrich" in steps:
        enrich.run(con, env, refresh)
        styles.run(con, env, refresh)
        tmdb.run(con, env, refresh)
    if "ingest" in steps or "enrich" in steps:
        film_match.run(con)
    if "build" in steps:
        df = aggregate.load_scrobbles(con, env["TIMEZONE"])
        data = {**aggregate.build(df), **aggregate_tags.build(df, con), "concerts": concerts.build(df),
                **film_stats.build(con)}
        print(f"Private page: {build_private.write(data)}")


if __name__ == "__main__":
    main(sys.argv[1:])
