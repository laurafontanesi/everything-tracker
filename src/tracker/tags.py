"""Tags from MusicBrainz or Last.fm: cleaning, and which ones to ignore."""

IGNORED_TAGS = {
    "seen live", "favorites", "favourites", "favorite", "favourite", "love", "loved",
    "awesome", "albums i own", "my favorite", "under 2000 listeners", "spotify",
    "female vocalists", "male vocalists", "female vocalist", "male vocalist", "all",
    "check out", "good", "cool", "amazing", "best", "genius", "music",
    "composer", "french", "italian",
}


def clean_tag(tag: str) -> str:
    return " ".join(tag.lower().replace("_", " ").split())


def keep_tag(tag: str, artist: str) -> bool:
    return bool(tag) and tag not in IGNORED_TAGS and tag != artist.lower() and not tag.isdigit()
