"""Tests for vlr.gg match card extraction.

Fixtures are real event pages captured from vlr.gg, trimmed to the bracket container.
"""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from icalendar import Calendar

from src.models import Match, Tournament
from src.scraper import parse_event_list, parse_matches_from_soup, parse_phase
from update_calendar import create_calendar, merge_matches

FIXTURES = Path(__file__).parent / "fixtures"

EVENT = Tournament(
    event_id="3179",
    name="VCT 2027: Test Event",
    url="https://www.vlr.gg/event/3179/example",
)


def load_matches(fixture: str) -> dict[str, Match]:
    soup = BeautifulSoup((FIXTURES / fixture).read_text(), "html.parser")
    return parse_matches_from_soup(soup, EVENT)


def test_mixed_suffix_bracket_keeps_every_card():
    """A page mixing `-ubqf` and `-ubsf` cards must yield all of them, not just one shape."""
    matches = load_matches("bracket_mixed.html")

    assert len(matches) == 14
    assert all(match.datetime_utc is not None for match in matches.values())
    assert all(match.team1 and match.team2 for match in matches.values())


def test_group_letter_suffix_bracket_keeps_every_card():
    """`-ubsf-a` style suffixes were invisible to the old suffix whitelist."""
    matches = load_matches("bracket_grouped.html")

    assert len(matches) == 14
    grouped = matches["795963"]
    assert grouped.phase == "Upper Semifinal A"
    assert grouped.datetime_utc == datetime(2026, 12, 5, 7, 0, tzinfo=timezone.utc)


def test_unseeded_match_stays_tbd():
    """An unseeded card must not leak its rendered timestamp into the team name."""
    matches = load_matches("bracket_mixed.html")

    unseeded = matches["793739"]
    assert (unseeded.team1, unseeded.team2) == ("TBD", "TBD")
    assert unseeded.datetime_utc == datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc)
    assert unseeded.summary.endswith("(Upper Semifinal)")


def test_seeded_match_reads_teams_times_and_scores():
    matches = load_matches("bracket_mixed.html")

    seeded = matches["793735"]
    assert (seeded.team1, seeded.team2) == ("Cloud9", "QoR")
    assert seeded.datetime_utc == datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc)
    assert seeded.phase == "Upper Quarterfinal"
    assert seeded.match_url.endswith("-ubqf")


def test_large_bracket_cards_are_parsed():
    """`.bk-item` cards are the second bracket widget and carry the same data."""
    matches = load_matches("bk_items.html")

    assert len(matches) == 6
    assert all(match.datetime_utc is not None for match in matches.values())
    assert all(match.team1 != "TBD" for match in matches.values())


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("/1/a-vs-b-vct-2027-x-ubqf", "Upper Quarterfinal"),
        ("/1/a-vs-b-vct-2027-x-gf", "Grand Final"),
        ("/1/a-vs-b-vct-2027-x-opening-a", "Opening Round A"),
        ("/1/a-vs-b-vct-2027-x-qualifier-2-ro512", "Qualifier 2 Round of 512"),
        ("/1/a-vs-b-vct-2027-x", ""),
    ],
)
def test_parse_phase(href, expected):
    assert parse_phase(href) == expected


def test_merge_updates_time_without_duplicating():
    calendar = create_calendar()
    existing: dict = {}

    first = Match(
        match_id="1",
        event_name="Event",
        phase="Grand Final",
        team1="A",
        team2="B",
        datetime_utc=datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc),
        match_url="https://www.vlr.gg/1/x",
    )
    assert merge_matches(calendar, existing, [first])["added"] == 1

    rescheduled = Match(
        match_id="1",
        event_name="Event",
        phase="Grand Final",
        team1="A",
        team2="B",
        datetime_utc=datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc),
        match_url="https://www.vlr.gg/1/x",
    )
    assert merge_matches(calendar, existing, [rescheduled])["updated"] == 1

    events = Calendar.from_ical(calendar.to_ical()).walk("VEVENT")
    assert len(list(events)) == 1
    assert existing["match-1@vlr.gg"].get("dtstart").dt == datetime(
        2026, 12, 2, 22, 0, tzinfo=timezone.utc
    )


def test_event_list_reads_names_and_skips_non_event_links():
    soup = BeautifulSoup(
        """
        <a href="/event/3179/vct-2027-america-kickoff-north-america-qualifier-playoffs">
          <div class="event-item-title">VCT 2027: America Kickoff - North America Qualifier Playoffs</div>
        </a>
        <a href="/team/1/example">Example</a>
        """,
        "html.parser",
    )

    events = parse_event_list(soup)

    assert len(events) == 1
    assert events[0].name == "VCT 2027: America Kickoff - North America Qualifier Playoffs"
    assert events[0].url == "https://www.vlr.gg/event/3179/vct-2027-america-kickoff-north-america-qualifier-playoffs"


def test_event_fetch_failure_is_not_silently_empty(monkeypatch):
    """A failed event fetch must raise, or the audit can pass without checking anything."""
    import requests

    from src import scraper

    def boom(url):
        raise requests.ConnectionError("unreachable")

    monkeypatch.setattr(scraper, "get_soup", boom)

    with pytest.raises(requests.ConnectionError):
        scraper.parse_event_matches(EVENT)


def test_event_name_falls_back_to_slug():
    soup = BeautifulSoup(
        '<a href="/event/42/vct-2027-emea-kickoff"><span>no title node</span></a>',
        "html.parser",
    )

    events = parse_event_list(soup)

    assert events[0].name == "Vct 2027 Emea Kickoff"


def test_excluded_event_fragments_are_recognised():
    from src.scraper import is_excluded_event

    def event(name):
        return Tournament(event_id="1", name=name, url="https://www.vlr.gg/event/1/x")

    assert is_excluded_event(event("VCT 2027: EMEA Kickoff - Europe Open Qualifier"))
    assert is_excluded_event(event("China National Tournament Season 7: Finals"))
    assert not is_excluded_event(event("VCT 2027: EMEA Kickoff - Europe Qualifier Playoffs"))
    assert not is_excluded_event(event("VCT 2027: America Kickoff - Brazil Qualifier Playoffs"))


def _match(match_id: str, event_name: str) -> Match:
    return Match(
        match_id=match_id,
        event_name=event_name,
        phase="Upper Quarterfinal",
        team1="A",
        team2="B",
        datetime_utc=datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc),
        match_url=f"https://www.vlr.gg/{match_id}/x",
    )


def test_prune_drops_only_excluded_events():
    from update_calendar import prune_events

    calendar = create_calendar()
    existing: dict = {}
    merge_matches(
        calendar,
        existing,
        [
            _match("1", "VCT 2027: EMEA Kickoff - Europe Open Qualifier"),
            _match("2", "VCT 2027: EMEA Kickoff - Europe Qualifier Playoffs"),
            _match("3", "China National Tournament Season 7: Finals"),
        ],
    )

    removed = prune_events(
        calendar,
        existing,
        [
            Tournament(
                event_id="1",
                name="VCT 2027: EMEA Kickoff - Europe Open Qualifier",
                url="https://www.vlr.gg/event/1/vct-2027-emea-kickoff-europe-open-qualifier",
            ),
            Tournament(
                event_id="3",
                name="China National Tournament Season 7: Finals",
                url="https://www.vlr.gg/event/3/china-national-tournament-season-7-finals",
            ),
        ],
    )

    assert removed == 2
    assert list(existing) == ["match-2@vlr.gg"]
    assert len(list(Calendar.from_ical(calendar.to_ical()).walk("VEVENT"))) == 1


def test_rename_folds_legacy_event_names():
    from update_calendar import rename_legacy_events

    calendar = create_calendar()
    existing: dict = {}
    merge_matches(
        calendar,
        existing,
        [_match("1", "VCT 2027 America Kickoff Brazil Qualifier Playoffs")],
    )

    event = Tournament(
        event_id="3183",
        name="VCT 2027: America Kickoff - Brazil Qualifier Playoffs",
        url="https://www.vlr.gg/event/3183/vct-2027-america-kickoff-brazil-qualifier-playoffs",
    )

    assert rename_legacy_events(calendar, [event]) == 1
    assert existing["match-1@vlr.gg"]["summary"].startswith(
        "VCT 2027: America Kickoff - Brazil Qualifier Playoffs - A vs B"
    )
