# Everything Tracker

Personal dashboard of my music listening (Last.fm), film ratings (IMDb, RateYourMusic) and reading (Goodreads). The published page shows aggregates only; the data stays private.

## Run

```
conda env create -f environment.yml    # once
conda activate everything-tracker
pytest
python -m tracker                      # read the newest export, build the page
python -m tracker enrich build         # after a new export: tags, covers, pictures for new artists and albums
```

Reads exports and `.env` from `../private/`, writes `../private/everything-tracker.html`.
