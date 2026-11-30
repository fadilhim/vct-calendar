"""Data models for the VCT calendar."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Tournament:
    """A VCT event, e.g. "VCT 2027: America Kickoff - North America Qualifier Playoffs"."""

    event_id: str
    name: str
    url: str


@dataclass
class Match:
    """A single match on a VCT event page."""

    match_id: str
    event_name: str
    phase: str
    team1: str
    team2: str
    datetime_utc: Optional[datetime]
    match_url: str
    score1: Optional[str] = None
    score2: Optional[str] = None

    @property
    def uid(self) -> str:
        """Stable ICS identity. Must not change, or subscribers get duplicate events."""
        return f"match-{self.match_id}@vlr.gg"

    @property
    def summary(self) -> str:
        title = f"{self.event_name} - {self.team1} vs {self.team2}"
        return f"{title} ({self.phase})" if self.phase else title
