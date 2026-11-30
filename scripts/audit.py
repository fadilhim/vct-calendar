#!/usr/bin/env python3
"""Compare the published calendar against live vlr.gg schedules.

Reports events, matches, and kickoff times that differ between vlr.gg and the ICS,
plus event titles that still contain a timestamp. Exits non-zero on any delta so it
can gate a release.
"""

import argparse
import re
import sys
from pathlib import Path

from icalendar import Calendar

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.scraper import get_archive_events, get_vct_events, parse_event_matches

BAD_TITLE = re.compile(r"\d{1,2}:\d{2}\s*[ap]m|WIB")


def load_calendar_events(path: str) -> dict:
    with open(path, "rb") as handle:
        calendar = Calendar.from_ical(handle.read())

    return {
        str(component.get("uid", "")): component
        for component in calendar.walk("VEVENT")
        if component.get("uid")
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", default="vct-2026.ics", help="Path to the ICS file.")
    parser.add_argument(
        "--archive-pages",
        type=int,
        default=0,
        help="Also check the newest N pages of the VCT archive, to catch events the index dropped.",
    )
    args = parser.parse_args()

    calendar_events = load_calendar_events(args.calendar)
    print(f"Calendar: {len(calendar_events)} events in {args.calendar}")

    events, excluded = get_vct_events()
    if args.archive_pages:
        known_ids = {event.event_id for event in events}
        archived = get_archive_events(args.archive_pages)
        events += [event for event in archived if event.event_id not in known_ids]
    print(f"vlr.gg: {len(events)} events ({len(excluded)} excluded by config)")

    missing_events = []
    missing_matches = []
    time_mismatches = []

    for event in events:
        scheduled = [match for match in parse_event_matches(event) if match.datetime_utc]
        if not scheduled:
            continue
        if not any(match.uid in calendar_events for match in scheduled):
            missing_events.append((event, len(scheduled)))
            continue
        for match in scheduled:
            current = calendar_events.get(match.uid)
            if current is None:
                missing_matches.append((event.name, match))
            elif current.get("dtstart").dt != match.datetime_utc:
                time_mismatches.append((match, current.get("dtstart").dt))

    bad_titles = [
        (uid, str(event.get("summary", "")))
        for uid, event in calendar_events.items()
        if BAD_TITLE.search(str(event.get("summary", "")))
    ]

    for event, count in missing_events:
        print(f"MISSING EVENT   {event.name} ({count} scheduled matches) {event.url}")
    for name, match in missing_matches:
        print(f"MISSING MATCH   {name} | {match.team1} vs {match.team2} | {match.datetime_utc}")
    for match, calendar_start in time_mismatches:
        print(f"TIME MISMATCH   {match.match_id} vlr {match.datetime_utc} calendar {calendar_start}")
    for uid, summary in bad_titles:
        print(f"BAD TITLE       {uid} {summary}")

    total = len(missing_events) + len(missing_matches) + len(time_mismatches) + len(bad_titles)
    print(
        f"\nmissing events {len(missing_events)}, missing matches {len(missing_matches)}, "
        f"time mismatches {len(time_mismatches)}, bad titles {len(bad_titles)}"
    )
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
