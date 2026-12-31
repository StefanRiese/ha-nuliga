"""One shared fetch per team: calendar feed, schedule, standings and match scores."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import Goals, Meeting, ParseError, Result, StandingsRow
from .client.api import NuLigaApi, NuLigaBlocked, NuLigaError
from .client.logic import (
    detect_changes,
    is_match_today,
    outcome,
    season_ended,
    standing_gaps,
    standing_of,
    table_change,
)
from .const import (
    BLOCK_BACKOFF_MAX_MINUTES,
    BLOCK_BACKOFF_START_MINUTES,
    CONF_CHAMPIONSHIP,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_MATCH_DAY_INTERVAL,
    CONF_PORTAL,
    CONF_SCAN_INTERVAL,
    CONF_TEAM_NAME,
    DEFAULT_MATCH_DAY_MINUTES,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    EVENT_MATCH_CHANGED,
    MAX_REPORTS_PER_REFRESH,
    MIN_INTERVAL_MINUTES,
    SIGNAL_CHANGE,
)

_LOGGER = logging.getLogger(__name__)
ISSUES_URL = "https://github.com/StefanRiese/ha-nuliga/issues"


@dataclass
class TeamData:
    """What the entities show. A part that could not be read keeps its last known data.

    ``errors`` names the parts that failed in the last refresh; ``results`` and
    ``standings`` are None only if they have not been read since the start.
    """

    meetings: list[Meeting]
    results: list[Result] | None = None
    standings: list[StandingsRow] | None = None
    goals: dict[str, Goals] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


type NuLigaConfigEntry = ConfigEntry["NuLigaCoordinator"]


def _issue_id(entry: ConfigEntry) -> str:
    return f"season_ended_{entry.entry_id}"


def _blocked_issue_id(entry: ConfigEntry) -> str:
    return f"portal_blocked_{entry.entry_id}"


def goals_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, list]]:
    """The scores read from match reports."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.goals")


def ranks_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, int]]:
    """The team's rank after each matchday."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.ranks")


def delete_issues(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))
    ir.async_delete_issue(hass, DOMAIN, _blocked_issue_id(entry))


class Backoff:
    """How long to leave the portal alone after a refusal (HTTP 403), longer each time."""

    def __init__(self) -> None:
        self.until: datetime | None = None
        self._wait: timedelta | None = None

    @property
    def active(self) -> bool:
        return self.until is not None and dt_util.utcnow() < self.until

    def refused(self) -> bool:
        """Start a new wait. False if one is running: one refusal per wait counts."""
        if self.active:
            return False
        start = timedelta(minutes=BLOCK_BACKOFF_START_MINUTES)
        longest = timedelta(minutes=BLOCK_BACKOFF_MAX_MINUTES)
        self._wait = start if self._wait is None else min(self._wait * 2, longest)
        self.until = dt_util.utcnow() + self._wait
        return True

    def clear(self) -> None:
        self.until = self._wait = None


class NuLigaCoordinator(DataUpdateCoordinator[TeamData]):
    config_entry: NuLigaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NuLigaConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=self._normal_interval(entry),
        )
        self.api = NuLigaApi(
            async_get_clientsession(hass), entry.data[CONF_PORTAL], hass.async_add_executor_job
        )
        self.last_change = None
        self.changes: list[dict] = []
        self._goals: dict[str, Goals] = {}
        # How often a report could not be read since the start.
        self._report_failures: dict[str, int] = {}
        self._store = goals_store(hass, entry.entry_id)
        self._rank_store = ranks_store(hass, entry.entry_id)
        # rank of the team after n played matches, as last seen
        self.rank_history: dict[int, int] = {}
        # Refused league pages (or calendar) pause the league pages and the reports,
        # refused reports only the reports.
        self._pages = Backoff()
        self._reports = Backoff()

    @property
    def blocked_until(self) -> datetime | None:
        """Set while the portal refuses us: league pages wait until then."""
        return self._pages.until

    @property
    def reports_blocked_until(self) -> datetime | None:
        """Set while the portal refuses match reports: only they wait until then."""
        return self._reports.until

    @staticmethod
    def _minutes(entry: ConfigEntry, key: str, default: int) -> timedelta:
        # Options saved before the minimum was raised may hold a smaller value.
        return timedelta(minutes=max(entry.options.get(key, default), MIN_INTERVAL_MINUTES))

    @classmethod
    def _normal_interval(cls, entry: ConfigEntry) -> timedelta:
        return cls._minutes(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_MINUTES)

    def _next_interval(self, data: TeamData) -> timedelta:
        """Poll faster on a match day, as set in the options."""
        normal = self._normal_interval(self.config_entry)
        if is_match_today(data.meetings, dt_util.now()):
            fast = self._minutes(
                self.config_entry, CONF_MATCH_DAY_INTERVAL, DEFAULT_MATCH_DAY_MINUTES
            )
            return min(normal, fast)
        return normal

    async def _async_setup(self) -> None:
        stored = await self._store.async_load() or {}
        for report_id, values in stored.items():
            try:
                self._goals[report_id] = Goals(*values)
            except TypeError:
                continue
        for played, rank in (await self._rank_store.async_load() or {}).items():
            if str(played).isdigit() and isinstance(rank, int):
                self.rank_history[int(played)] = rank

    async def _async_update_data(self) -> TeamData:
        data = self.config_entry.data
        championship, group = data[CONF_CHAMPIONSHIP], data[CONF_GROUP]
        if self._pages.active:
            # Asking again while refused may keep the block in place.
            calendar = await self._capture(self.api.meetings(data[CONF_ICS_URL]))
            schedule = standings = NuLigaBlocked("backing off")
        else:
            calendar, schedule, standings = await asyncio.gather(
                self.api.meetings(data[CONF_ICS_URL]),
                self.api.schedule(championship, group),
                self.api.standings(championship, group),
                return_exceptions=True,
            )
        if isinstance(calendar, NuLigaBlocked):
            self._refused()
        errors: dict[str, str] = {}
        if isinstance(calendar, (NuLigaError, ParseError, ValueError)):
            if self.data is None:
                # The calendar is the core data; without any the setup is retried.
                self._update_blocked_issue()
                raise UpdateFailed(f"Calendar refresh failed: {calendar}") from None
            if "calendar" not in self.data.errors:  # log once, not at every refresh
                _LOGGER.warning("Calendar refresh failed, keeping the old data: %s", calendar)
            errors["calendar"] = type(calendar).__name__
            calendar = self.data.meetings
        elif isinstance(calendar, BaseException):
            raise calendar
        for name, value in (("results", schedule), ("standings", standings)):
            if isinstance(value, (NuLigaError, ParseError)):
                errors[name] = type(value).__name__
            elif isinstance(value, BaseException):
                raise value
        results = None if "results" in errors else schedule
        standing_rows = None if "standings" in errors else standings
        if not self._pages.active:
            if isinstance(schedule, NuLigaBlocked) or isinstance(standings, NuLigaBlocked):
                self._refused()
            elif results is not None or standing_rows is not None:
                self._accepted()

        if results is not None:
            await self._update_goals(results, errors)
        if standing_rows is not None:
            await self._record_rank(standing_rows)
        if self.data is not None:
            # Only now: old data must not count as an answer or be recorded again.
            results = self.data.results if results is None else results
            standing_rows = self.data.standings if standing_rows is None else standing_rows
        new = TeamData(calendar, results, standing_rows, dict(self._goals), errors)
        self.update_interval = self._next_interval(new)
        self._update_repair_issue(new)
        self._update_blocked_issue()
        if self.data is not None:
            self._fire_changes(new)
        return new

    async def _record_rank(self, standings: list[StandingsRow]) -> None:
        row = standing_of(standings, self.config_entry.data[CONF_TEAM_NAME])
        if row is not None and self.rank_history.get(row.played) != row.rank:
            self.rank_history[row.played] = row.rank
            await self._rank_store.async_save({str(k): v for k, v in self.rank_history.items()})

    async def _update_goals(self, results: list[Result], errors: dict[str, str]) -> None:
        """Read the final score of our played matches, a few per refresh."""
        data = self.config_entry.data
        team = data[CONF_TEAM_NAME]
        old = {r.number: r for r in (self.data.results or [])} if self.data else {}
        changed = False
        for result in results:
            before = old.get(result.number)
            if (
                before is not None
                and result.report_id
                and (before.home_points, before.away_points)
                != (result.home_points, result.away_points)
                and self._goals.pop(result.report_id, None) is not None
            ):
                changed = True  # a corrected result: read the report again
        wanted = [
            r
            for r in results
            if r.played
            and r.report_id
            and team in (r.home, r.away)
            and r.report_id not in self._goals
        ]
        # Newest first: a match just played gets its goals at once, older ones follow.
        wanted.sort(key=lambda r: (r.start is not None, r.start or 0), reverse=True)
        # Reports that failed before wait behind the others, so they cannot block them.
        wanted.sort(key=lambda r: self._report_failures.get(r.report_id, 0))
        if self._pages.active or self._reports.active:
            wanted = []  # refused: do not ask for more
        elif not wanted:
            self._reports.clear()  # nothing left to ask for
        failed = 0
        for result in wanted[:MAX_REPORTS_PER_REFRESH]:
            try:
                self._goals[result.report_id] = await self.api.report_score(
                    result.report_id, data[CONF_CHAMPIONSHIP], data[CONF_GROUP]
                )
                self._report_failures.pop(result.report_id, None)
                self._reports.clear()
                changed = True
            except NuLigaBlocked:
                failed += 1
                self._reports_refused()
                break  # the remaining reports would be refused as well
            except (NuLigaError, ParseError):
                failed += 1
                self._report_failures[result.report_id] = (
                    self._report_failures.get(result.report_id, 0) + 1
                )
        if failed:
            errors["goals"] = f"{failed} reports unavailable"
        if changed:
            await self._store.async_save(
                {key: [g.home, g.away, g.half_home, g.half_away] for key, g in self._goals.items()}
            )

    @staticmethod
    async def _capture(awaitable):
        """Await like ``asyncio.gather(..., return_exceptions=True)`` does for one call."""
        try:
            return await awaitable
        except Exception as error:  # noqa: BLE001 - sorted out by the caller
            return error

    def _refused(self) -> None:
        """A league page or the calendar was refused: leave the league pages alone."""
        if self._pages.refused():
            _LOGGER.warning(
                "nuLiga portal %s refuses requests (HTTP 403); table and results are paused "
                "until %s",
                self.config_entry.data[CONF_PORTAL],
                self._local(self._pages.until),
            )

    def _reports_refused(self) -> None:
        """A match report was refused although the league pages came through."""
        if self._reports.refused():
            _LOGGER.warning(
                "nuLiga portal %s refuses match reports (HTTP 403); they are paused until %s",
                self.config_entry.data[CONF_PORTAL],
                self._local(self._reports.until),
            )

    def _accepted(self) -> None:
        """A league page came through: the block, if any, is over."""
        if self._pages.until is not None:
            _LOGGER.info("nuLiga portal %s answers again", self.config_entry.data[CONF_PORTAL])
        self._pages.clear()

    @staticmethod
    def _local(when: datetime) -> str:
        return dt_util.as_local(when).strftime("%Y-%m-%d %H:%M")

    def _update_blocked_issue(self) -> None:
        """One repair while something is refused; the league pages matter more."""
        entry = self.config_entry
        until = self.blocked_until or self.reports_blocked_until
        if until is None:
            ir.async_delete_issue(self.hass, DOMAIN, _blocked_issue_id(entry))
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            _blocked_issue_id(entry),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="portal_blocked" if self.blocked_until else "reports_blocked",
            translation_placeholders={
                "team": entry.title,
                "portal": entry.data[CONF_PORTAL],
                "retry": self._local(until),
                "issues_url": ISSUES_URL,
            },
        )

    def _update_repair_issue(self, data: TeamData) -> None:
        entry = self.config_entry
        if season_ended(data.meetings, dt_util.now()):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                _issue_id(entry),
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="season_ended",
                translation_placeholders={"team": entry.title},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, _issue_id(entry))

    def remove_repair_issue(self) -> None:
        delete_issues(self.hass, self.config_entry)

    def _fire_changes(self, new: TeamData) -> None:
        team = self.config_entry.data[CONF_TEAM_NAME]
        # Results read for the first time since the start are not news.
        known = new.results if self.data.results is None else self.data.results
        changes = detect_changes(
            self.data.meetings,
            new.meetings,
            known or [],
            new.results or [],
            dt_util.now(),
            team,
        )
        by_number = {r.number: r for r in (new.results or [])}
        for change in changes:
            is_home = change["home"] == team
            change["team_is_home"] = is_home
            change["opponent"] = change["away"] if is_home else change["home"]
            if change["change"] == "result" and (result := by_number.get(change["number"])):
                change["outcome"] = outcome(result, team)
                goals = new.goals.get(result.report_id or "")
                if goals is not None:  # known only once the match report is online
                    change["goals"] = f"{goals.home}:{goals.away}"
                    if goals.half_home is not None:
                        change["half_time"] = f"{goals.half_home}:{goals.half_away}"
        table = table_change(self.data.standings, new.standings, team)
        if table is not None:
            gaps = standing_gaps(new.standings or [], team) or {}
            table["team_above"] = gaps.get("team_above", "")
            changes.append(table)
        if not changes:
            return
        self.last_change = dt_util.utcnow()
        self.changes = changes[-10:]
        for change in changes:
            self.hass.bus.async_fire(
                EVENT_MATCH_CHANGED, {"entry_id": self.config_entry.entry_id, **change}
            )
            async_dispatcher_send(
                self.hass, SIGNAL_CHANGE.format(self.config_entry.entry_id), dict(change)
            )
