#!/usr/bin/env python3
"""Update the VCT ICS calendar with the latest schedules from vlr.gg."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from icalendar import Calendar, vDatetime

sys.path.insert(0, str(Path(__file__).parent))

from src.calendar_generator import UTC, create_calendar, match_to_event
from src.models import Match, Tournament
from src.scraper import get_vct_events, legacy_event_name, scrape_events

CALENDAR_FILE = "vct-2026.ics"

UPDATABLE_FIELDS = ("summary", "dtstart", "dtend", "status")


def load_calendar(path: str) -> tuple[Calendar, dict]:
    """Load the existing calendar, or start a fresh one if there is no file yet."""
    if not Path(path).exists():
        return create_calendar(), {}

    with open(path, "rb") as handle:
        calendar = Calendar.from_ical(handle.read())

    existing = {
        str(component.get("uid", "")): component
        for component in calendar.walk("VEVENT")
        if component.get("uid")
    }
    return calendar, existing


def merge_matches(calendar: Calendar, existing: dict, matches: list[Match]) -> dict:
    """Upsert matches into the calendar by UID.

    Existing events are never removed: past results stay in the calendar, and a match
    that temporarily disappears from vlr does not vanish from someone's calendar.
    """
    stats = {"added": 0, "updated": 0, "unchanged": 0, "unscheduled": 0}

    for match in matches:
        event = match_to_event(match)
        if event is None:
            stats["unscheduled"] += 1
            continue

        uid = match.uid
        if uid not in existing:
            calendar.add_component(event)
            existing[uid] = event
            stats["added"] += 1
            continue

        current = existing[uid]
        changes = []

        if str(current.get("summary", "")) != str(event.get("summary", "")):
            changes.append("summary")

        current_start = current.get("dtstart")
        if current_start is not None and current_start.dt != event.get("dtstart").dt:
            changes.append("time")

        if str(current.get("status", "")) != str(event.get("status", "")):
            changes.append("status")

        if not changes:
            stats["unchanged"] += 1
            continue

        for field in UPDATABLE_FIELDS:
            current[field] = event[field]
        current["dtstamp"] = vDatetime(datetime.now(UTC))
        stats["updated"] += 1
        print(f"  Updated {uid}: {', '.join(changes)}")

    return stats


def write_calendar(calendar: Calendar, path: str) -> None:
    with open(path, "wb") as handle:
        handle.write(calendar.to_ical())


def prune_events(calendar: Calendar, existing: dict, excluded: list[Tournament]) -> int:
    """Drop every event belonging to an excluded event, and return how many went.

    Matches both the name vlr.gg shows now and the slug-derived name earlier runs
    wrote, so a renamed event is still removed.
    """
    prefixes = []
    for event in excluded:
        prefixes.append(f"{event.name} - ")
        legacy = legacy_event_name(event.url)
        if legacy != event.name:
            prefixes.append(f"{legacy} - ")
    if not prefixes:
        return 0

    prefixes = tuple(prefixes)
    removed = 0
    for component in list(calendar.walk("VEVENT")):
        if not str(component.get("summary", "")).startswith(prefixes):
            continue
        calendar.subcomponents.remove(component)
        existing.pop(str(component.get("uid", "")), None)
        removed += 1

    return removed


def rename_legacy_events(calendar: Calendar, events: list[Tournament]) -> int:
    """Rewrite the old slug-derived event names to the names vlr.gg shows now.

    Earlier runs named events from their URL slug, so a match that is no longer
    scraped (its card lost its timestamp) keeps a second, differently named copy of
    the same event in the calendar.
    """
    renames = {}
    for event in events:
        legacy = legacy_event_name(event.url)
        if legacy != event.name:
            renames[f"{legacy} - "] = f"{event.name} - "

    renamed = 0
    for component in calendar.walk("VEVENT"):
        summary = str(component.get("summary", ""))
        for legacy_prefix, current_prefix in renames.items():
            if summary.startswith(legacy_prefix):
                component["summary"] = current_prefix + summary[len(legacy_prefix):]
                renamed += 1
                break

    return renamed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calendar", default=CALENDAR_FILE, help="Path to the ICS file.")
    args = parser.parse_args()

    calendar, existing = load_calendar(args.calendar)
    print(f"Loaded {len(existing)} existing events from {args.calendar}")

    print("Fetching VCT events from vlr.gg...")
    events, excluded = get_vct_events()
    print(f"Found {len(events)} events ({len(excluded)} excluded by config)")

    matches = scrape_events(events)
    if not matches:
        print("ERROR: scraped no matches, refusing to write the calendar.", file=sys.stderr)
        return 1

    stats = merge_matches(calendar, existing, matches)
    pruned = prune_events(calendar, existing, excluded)
    renamed = rename_legacy_events(calendar, events)
    write_calendar(calendar, args.calendar)

    print(f"\nWrote {args.calendar} with {len(existing)} events")
    print(
        f"  added {stats['added']}, updated {stats['updated']}, "
        f"unchanged {stats['unchanged']}, unscheduled {stats['unscheduled']}"
    )
    print(f"  pruned {pruned} excluded, renamed {renamed} legacy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
