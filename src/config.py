"""Configuration for the VCT calendar scraper."""

BASE_URL = "https://www.vlr.gg"

# Rolling window of every stage of the current season (Kickoff, Masters, Champions,
# Cups). The site rolls this over by itself, so no stage ids are configured here.
VCT_INDEX_URL = f"{BASE_URL}/vct/?region=all&stage=all"

# Full VCT archive, newest first. Used by scripts/audit.py and scripts/backfill.py.
VCT_ARCHIVE_URL = f"{BASE_URL}/events/?tier=60"

# Event page tabs that can hold matches.
EVENT_TABS = ("", "/playoffs", "/group-stage", "/swiss-stage")

# Event names containing any of these fragments are kept out of the calendar. Open
# qualifiers are amateur brackets with hundreds of matches, and the China National
# Tournament is not a VCT event.
EXCLUDED_EVENT_NAME_FRAGMENTS = ("Open Qualifier", "China National Tournament")

REQUEST_DELAY = 1.0
REQUEST_TIMEOUT = 30
REQUEST_RETRIES = 2

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
