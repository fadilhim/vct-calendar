"""Focused tests for connection reuse and event stage discovery."""

import pytest
import requests
from bs4 import BeautifulSoup

from src import scraper
from src.models import Tournament

EVENT = Tournament(
    event_id="3179",
    name="Test Event",
    url="https://www.vlr.gg/event/3179/example",
)


def test_event_stage_discovery_uses_navigation_not_guessed_paths(monkeypatch):
    overview = BeautifulSoup(
        """
        <a class="wf-subnav-item mod-active"
           href="/event/3179/example/playoffs">Playoffs</a>
        <a class="wf-subnav-item"
           href="/event/3179/example/new-stage">New stage</a>
        <a class="wf-subnav-item"
           href="https://www.vlr.gg/event/3179/example/new-stage/">Duplicate</a>
        <a class="wf-subnav-item"
           href="/event/9999/other/group-stage">Other event</a>
        <a class="wf-subnav-item"
           href="https://example.com/event/3179/example/stage">External</a>
        <a href="/event/stats/3179/example">Stats</a>
        <a title="A vs. B" href="/123456/a-vs-b-gf">
          <span data-utc-ts="1796335200"></span>
        </a>
        """,
        "html.parser",
    )
    stage = BeautifulSoup(
        """
        <a title="C vs. D" href="/123457/c-vs-d-sf">
          <span data-utc-ts="1796248800"></span>
        </a>
        """,
        "html.parser",
    )
    pages = {EVENT.url: overview, EVENT.url + "/new-stage": stage}
    fetched = []

    def get_soup(url):
        fetched.append(url)
        return pages[url]

    monkeypatch.setattr(scraper, "get_soup", get_soup)

    matches = scraper.parse_event_matches(EVENT)

    assert fetched == list(pages)
    assert {match.match_id for match in matches} == {"123456", "123457"}


def test_event_without_stages_only_fetches_overview(monkeypatch):
    fetched = []

    def get_soup(url):
        fetched.append(url)
        return BeautifulSoup("", "html.parser")

    monkeypatch.setattr(scraper, "get_soup", get_soup)

    assert scraper.parse_event_matches(EVENT) == []
    assert fetched == [EVENT.url]


def test_stage_fetch_failure_propagates(monkeypatch):
    def get_soup(url):
        if url != EVENT.url:
            raise requests.ConnectionError("stage unreachable")
        return BeautifulSoup(
            '<a class="wf-subnav-item" href="/event/3179/example/groups">Groups</a>',
            "html.parser",
        )

    monkeypatch.setattr(scraper, "get_soup", get_soup)

    with pytest.raises(requests.ConnectionError, match="stage unreachable"):
        scraper.parse_event_matches(EVENT)


def test_get_page_reuses_session_and_preserves_request_delay(monkeypatch):
    calls = []
    delays = []

    def session_get(url, *, timeout):
        calls.append((url, timeout))
        response = requests.Response()
        response.status_code = 200
        response.url = url
        response._content = b"<html></html>"
        return response

    monkeypatch.setattr(scraper.HTTP_SESSION, "get", session_get)
    monkeypatch.setattr(scraper.time, "sleep", delays.append)

    for _ in range(2):
        _, final_url = scraper.get_page(EVENT.url)
        assert final_url == EVENT.url

    assert calls == [(EVENT.url, scraper.REQUEST_TIMEOUT)] * 2
    assert delays == [scraper.REQUEST_DELAY] * 2
    assert scraper.HTTP_SESSION.headers["User-Agent"] == scraper.HEADERS["User-Agent"]
