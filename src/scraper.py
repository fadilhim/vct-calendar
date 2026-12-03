"""Scraper for vlr.gg VCT data.

vlr.gg renders match cards with several different widgets: `.bracket-item` on event
brackets, `.bk-item` on large open-qualifier brackets, `.wf-module-item` in the event
sidebar. All of them carry the same two machine-readable facts:

  * `data-utc-ts` - the authoritative kickoff time as a UTC epoch.
  * `title` - "Team A vs. Team B", with empty sides rendered as "TBD".

Reading those instead of the rendered text means extraction survives markup changes
and does not depend on the timezone vlr happens to render for the requesting IP.
"""

import re
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .config import (
    BASE_URL,
    EXCLUDED_EVENT_NAME_FRAGMENTS,
    HEADERS,
    REQUEST_DELAY,
    REQUEST_RETRIES,
    REQUEST_TIMEOUT,
    VCT_ARCHIVE_URL,
    VCT_INDEX_URL,
)
from .models import Match, Tournament

EVENT_HREF = re.compile(r"^/event/(\d+)/")
MATCH_HREF = re.compile(r"^/(\d{5,7})/")

# Share the connection pool across this single-threaded scraper's requests.
HTTP_SESSION = requests.Session()
HTTP_SESSION.headers.update(HEADERS)

# Trailing slug tokens that name a round, e.g. `...-ubsf-a` -> "Upper Semifinal A".
ROUND_LABELS = {
    "ubqf": "Upper Quarterfinal",
    "uqf": "Upper Quarterfinal",
    "usf": "Upper Semifinal",
    "ubsf": "Upper Semifinal",
    "ubf": "Upper Final",
    "mbf": "Middle Final",
    "lbf": "Lower Final",
    "gf": "Grand Final",
    "qf": "Quarterfinal",
    "sf": "Semifinal",
    "opening": "Opening Round",
    "winners": "Winners Round",
    "elim": "Elimination Round",
    "decider": "Decider",
    "swiss": "Swiss Round",
}

for _round in range(1, 6):
    ROUND_LABELS[f"ur{_round}"] = f"Upper Round {_round}"
    ROUND_LABELS[f"mr{_round}"] = f"Middle Round {_round}"
    ROUND_LABELS[f"lr{_round}"] = f"Lower Round {_round}"
    ROUND_LABELS[f"r{_round}"] = f"Round {_round}"

for _size in (512, 256, 128, 64, 32, 16, 8, 4):
    ROUND_LABELS[f"ro{_size}"] = f"Round of {_size}"


def get_page(url: str) -> tuple[BeautifulSoup, str]:
    """Fetch a page, returning the parsed soup and the final URL after redirects."""
    last_error = None

    for attempt in range(REQUEST_RETRIES + 1):
        try:
            response = HTTP_SESSION.get(url, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            time.sleep(REQUEST_DELAY)
            return BeautifulSoup(response.text, "html.parser"), response.url
        except requests.RequestException as error:
            last_error = error
            if attempt < REQUEST_RETRIES:
                print(f"    Request failed, retrying ({attempt + 1}/{REQUEST_RETRIES}): {url}")
                time.sleep(REQUEST_DELAY)

    raise last_error


def get_soup(url: str) -> BeautifulSoup:
    """Fetch a page and return a BeautifulSoup object, retrying on request errors."""
    return get_page(url)[0]


def parse_event_list(soup: BeautifulSoup) -> list[Tournament]:
    """Read event cards from the VCT index or the VCT archive."""
    events: dict[str, Tournament] = {}

    for card in soup.select("a[href]"):
        match = EVENT_HREF.match(card.get("href", ""))
        if match is None:
            continue

        event_id = match.group(1)
        if event_id in events:
            continue

        title = card.select_one(".event-item-title")
        name = " ".join(title.get_text(" ", strip=True).split()) if title else ""
        if not name:
            slug = card["href"].rstrip("/").rsplit("/", 1)[-1]
            name = slug.replace("-", " ").title()

        events[event_id] = Tournament(
            event_id=event_id,
            name=name,
            url=urljoin(BASE_URL, card["href"]),
        )

    return list(events.values())


def legacy_event_name(url: str) -> str:
    """The slug-derived event name that earlier versions wrote, e.g. "VCT 2027 America Kickoff"."""
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return slug.replace("-", " ").title().replace("Vct", "VCT").replace("Emea", "EMEA")


def is_excluded_event(event: Tournament) -> bool:
    """Whether an event matches one of the excluded name fragments."""
    name = event.name.lower()
    return any(fragment.lower() in name for fragment in EXCLUDED_EVENT_NAME_FRAGMENTS)


def get_vct_events() -> tuple[list[Tournament], list[Tournament]]:
    """Events to scrape, plus the events the config excludes.

    The excluded events come back so the calendar can drop entries an earlier run
    already wrote for them.
    """
    events = parse_event_list(get_soup(VCT_INDEX_URL))
    included = [event for event in events if not is_excluded_event(event)]
    excluded = [event for event in events if is_excluded_event(event)]
    return included, excluded


def get_archive_events(pages: int = 1) -> list[Tournament]:
    """Events from the VCT archive, newest first. Used for audits and backfills."""
    events: dict[str, Tournament] = {}

    for page in range(1, pages + 1):
        url = VCT_ARCHIVE_URL if page == 1 else f"{VCT_ARCHIVE_URL}&page={page}"
        for event in parse_event_list(get_soup(url)):
            events.setdefault(event.event_id, event)

    return list(events.values())


def parse_phase(href: str) -> str:
    """Read the round from a match URL slug, e.g. `...-qualifier-2-ubsf-a`."""
    segment = href.rstrip("/").rsplit("/", 1)[-1]
    tokens = segment.split("-")

    label = ""
    group = ""
    for index in range(len(tokens) - 1, -1, -1):
        if tokens[index] not in ROUND_LABELS:
            continue
        label = ROUND_LABELS[tokens[index]]
        # A single letter directly after the round token marks the group, e.g. `-ubsf-a`.
        trailing = tokens[index + 1:]
        if len(trailing) == 1 and len(trailing[0]) == 1 and trailing[0].isalpha():
            group = trailing[0].upper()
        break

    qualifier = ""
    qualifier_match = re.search(r"qualifier-(\d+)", segment)
    if qualifier_match:
        qualifier = f"Qualifier {qualifier_match.group(1)} "

    return " ".join(part for part in (f"{qualifier}{label}".strip(), group) if part)


def parse_teams(card) -> tuple[str, str]:
    """Team names from the card title attribute, falling back to the team name nodes."""
    title = (card.get("title") or "").strip()
    if " vs. " in title:
        team1, team2 = title.split(" vs. ", 1)
        return team1.strip() or "TBD", team2.strip() or "TBD"

    names = [
        " ".join(element.get_text(" ", strip=True).split())
        for element in card.select(".bracket-item-team-name, .bk-team-name")
    ]
    if len(names) >= 2:
        return names[0] or "TBD", names[1] or "TBD"

    return "TBD", "TBD"


def parse_scores(card) -> tuple[Optional[str], Optional[str]]:
    """Map scores from the card's team score nodes, if the match has been played."""
    values = [element.get_text(strip=True) for element in card.select('[class$="team-score"]')][:2]
    scores: list[Optional[str]] = [value if value.isdigit() else None for value in values]

    while len(scores) < 2:
        scores.append(None)

    return scores[0], scores[1]


def parse_matches_from_soup(soup: BeautifulSoup, event: Tournament) -> dict[str, Match]:
    """Extract every scheduled match card on one event page, keyed by match id."""
    matches: dict[str, Match] = {}

    for card in soup.select("a[href]"):
        match = MATCH_HREF.match(card.get("href", ""))
        if match is None:
            continue

        status = card.select_one("[data-utc-ts]")
        if status is None:
            continue

        raw_timestamp = status.get("data-utc-ts", "")
        if not raw_timestamp.isdigit():
            continue

        match_id = match.group(1)
        if match_id in matches:
            continue

        team1, team2 = parse_teams(card)
        score1, score2 = parse_scores(card)

        matches[match_id] = Match(
            match_id=match_id,
            event_name=event.name,
            phase=parse_phase(card["href"]),
            team1=team1,
            team2=team2,
            datetime_utc=datetime.fromtimestamp(int(raw_timestamp), timezone.utc),
            match_url=urljoin(BASE_URL, card["href"]),
            score1=score1,
            score2=score2,
        )

    return matches


def parse_event_stage_urls(soup: BeautifulSoup, event: Tournament) -> list[str]:
    """Discover bracket stage links; the overview already renders the active stage."""
    overview_url = event.url.rstrip("/")
    stage_prefix = overview_url + "/"
    stage_urls: dict[str, None] = {}

    for link in soup.select("a.wf-subnav-item[href]"):
        if "mod-active" in link.get("class", []):
            continue
        stage_url = urljoin(overview_url, link["href"]).rstrip("/")
        # Ignore other events, external hosts, and non-bracket navigation.
        if stage_url.startswith(stage_prefix):
            stage_urls[stage_url] = None

    return list(stage_urls)


def parse_event_matches(event: Tournament) -> list[Match]:
    """Read the overview and its linked bracket stages, propagating fetch failures."""
    soup = get_soup(event.url)
    matches = parse_matches_from_soup(soup, event)

    for stage_url in parse_event_stage_urls(soup, event):
        stage_soup = get_soup(stage_url)
        matches.update(parse_matches_from_soup(stage_soup, event))

    return list(matches.values())


def scrape_events(events: list[Tournament]) -> list[Match]:
    """Scrape matches for every event, logging per-event counts so drops are visible."""
    all_matches: list[Match] = []

    for event in events:
        matches = parse_event_matches(event)
        scheduled = sum(1 for match in matches if match.datetime_utc)
        print(f"  {event.name}: {scheduled} scheduled / {len(matches)} total")
        all_matches.extend(matches)

    return all_matches
