"""One shared fetch per team: calendar feed, schedule and standings."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import Meeting, ParseError, Result, StandingsRow
from .client.api import NuLigaApi, NuLigaError
from .client.logic import detect_changes
from .const import (
    CONF_CHAMPIONSHIP,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_PORTAL,
    DOMAIN,
    EVENT_MATCH_CHANGED,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class TeamData:
    meetings: list[Meeting]
    results: list[Result] | None = None
    standings: list[StandingsRow] | None = None
    errors: dict[str, str] = field(default_factory=dict)


type NuLigaConfigEntry = ConfigEntry["NuLigaCoordinator"]


class NuLigaCoordinator(DataUpdateCoordinator[TeamData]):
    config_entry: NuLigaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NuLigaConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
        )
        self.api = NuLigaApi(async_get_clientsession(hass), entry.data[CONF_PORTAL])
        self.last_change = None
        self.changes: list[dict] = []

    async def _async_update_data(self) -> TeamData:
        data = self.config_entry.data
        championship, group = data[CONF_CHAMPIONSHIP], data[CONF_GROUP]
        calendar, schedule, standings = await asyncio.gather(
            self.api.meetings(data[CONF_ICS_URL]),
            self.api.schedule(championship, group),
            self.api.standings(championship, group),
            return_exceptions=True,
        )
        if isinstance(calendar, (NuLigaError, ParseError, ValueError)):
            # The calendar is the core data; without it the update fails.
            raise UpdateFailed(f"Calendar refresh failed: {calendar}") from None
        if isinstance(calendar, BaseException):
            raise calendar
        errors: dict[str, str] = {}
        results = standing_rows = None
        for name, value in (("results", schedule), ("standings", standings)):
            if isinstance(value, (NuLigaError, ParseError)):
                errors[name] = type(value).__name__
            elif isinstance(value, BaseException):
                raise value
        if "results" not in errors:
            results = schedule
        if "standings" not in errors:
            standing_rows = standings
        new = TeamData(calendar, results, standing_rows, errors)
        if self.data is not None:
            now = dt_util.now()
            changes = detect_changes(
                self.data.meetings,
                new.meetings,
                self.data.results or [],
                new.results if new.results is not None else (self.data.results or []),
                now,
            )
            if changes:
                self.last_change = dt_util.utcnow()
                self.changes = changes[-10:]
                for change in changes:
                    self.hass.bus.async_fire(
                        EVENT_MATCH_CHANGED,
                        {"entry_id": self.config_entry.entry_id, **change},
                    )
        return new
