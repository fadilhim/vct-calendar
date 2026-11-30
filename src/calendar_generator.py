"""ICS calendar generation utilities."""

from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event

from .models import Match

UTC = ZoneInfo("UTC")

# vlr.gg does not publish match durations. Two hours covers a Bo3 plus pre-show.
MATCH_DURATION = timedelta(hours=2)


def create_calendar() -> Calendar:
    """Create a new ICS calendar with proper headers."""
    cal = Calendar()
    cal.add("prodid", "-//VCT Calendar//vlr.gg//EN")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("method", "PUBLISH")
    cal.add("x-wr-calname", "Valorant Champions Tour")
    cal.add("x-wr-timezone", "UTC")
    return cal


def match_to_event(match: Match) -> Optional[Event]:
    """Convert a Match to an ICS Event, or None when vlr has not scheduled it yet."""
    if match.datetime_utc is None:
        return None

    event = Event()
    event.add("uid", match.uid)
    event.add("summary", match.summary)
    event.add("dtstart", match.datetime_utc)
    event.add("dtend", match.datetime_utc + MATCH_DURATION)
    event.add("description", f"Watch: {match.match_url}")
    event.add("url", match.match_url)
    event.add("dtstamp", datetime.now(UTC))

    if match.score1 and match.score2:
        event.add("status", "CONFIRMED")
    else:
        event.add("status", "TENTATIVE")

    return event
