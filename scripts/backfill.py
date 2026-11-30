#!/usr/bin/env python3
"""Merge specific vlr.gg events into the calendar.

For events that dropped off the VCT index before the updater saw them, for example
after the update job was down for a while. Accepts event URLs or bare event ids.

    python3 scripts/backfill.py https://www.vlr.gg/event/2766/valorant-champions-2026
    python3 scripts/backfill.py 2766 3166
"""

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import BASE_URL
from src.models import Tournament
from src.scraper import get_page, scrape_events
from update_calendar import CALENDAR_FILE, load_calendar, merge_matches, write_calendar

EVENT_ID = re.compile(r"(?:^|/event/)(\d+)")
EVENT_SLUG = re.compile(r"^/event/\d+/[a-z0-9-]+$")


def canonical_url(soup, event_id: str, fallback: str) -> str:
    """Event tabs only resolve with the slug, so keep the slugged URL when we can find it."""
    for anchor in soup.select(f'a[href^="/event/{event_id}/"]'):
        if EVENT_SLUG.match(anchor.get("href", "")):
            return urljoin(BASE_URL, anchor["href"])
    return fallback


def resolve_event(value: str) -> Tournament:
    """Turn an event URL or id into a Tournament, reading its canonical name and URL."""
    match = EVENT_ID.search(value)
    if match is None:
        raise SystemExit(f"Not an event URL or id: {value}")

    event_id = match.group(1)
    url = urljoin(BASE_URL, f"/event/{event_id}")
    soup, final_url = get_page(url)

    heading = soup.select_one("h1.event-header-main-title") or soup.select_one("h1")
    name = " ".join(heading.get_text(" ", strip=True).split()) if heading else ""
    if not name:
        raise SystemExit(f"Could not read the event name for {url}")

    return Tournament(
        event_id=event_id,
        name=name,
        url=canonical_url(soup, event_id, final_url),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", nargs="+", help="Event URLs or event ids.")
    parser.add_argument("--calendar", default=CALENDAR_FILE, help="Path to the ICS file.")
    args = parser.parse_args()

    calendar, existing = load_calendar(args.calendar)
    print(f"Loaded {len(existing)} existing events from {args.calendar}")

    events = [resolve_event(value) for value in args.events]
    for event in events:
        print(f"  {event.event_id} {event.name}")

    matches = scrape_events(events)
    if not matches:
        print("ERROR: scraped no matches, nothing to backfill.", file=sys.stderr)
        return 1

    stats = merge_matches(calendar, existing, matches)
    write_calendar(calendar, args.calendar)

    print(f"\nWrote {args.calendar} with {len(existing)} events")
    print(
        f"  added {stats['added']}, updated {stats['updated']}, "
        f"unchanged {stats['unchanged']}, unscheduled {stats['unscheduled']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
