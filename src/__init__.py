"""VCT Calendar - ICS generator for the Valorant Champions Tour."""

from .calendar_generator import create_calendar, match_to_event
from .models import Match, Tournament
from .scraper import (
    get_archive_events,
    get_vct_events,
    is_excluded_event,
    parse_event_matches,
    scrape_events,
)

__all__ = [
    "Match",
    "Tournament",
    "create_calendar",
    "get_archive_events",
    "get_vct_events",
    "is_excluded_event",
    "match_to_event",
    "parse_event_matches",
    "scrape_events",
]
