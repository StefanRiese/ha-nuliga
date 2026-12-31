"""Set up a team: portal and club number, then pick the team."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import ClubHit, ClubTeam, GroupTeam, ParseError
from .client.api import NuLigaApi, NuLigaError, normalize_host, valid_host
from .const import (
    CONF_CHAMPIONSHIP,
    CONF_CLUB,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_MATCH_DAY_INTERVAL,
    CONF_PORTAL,
    CONF_SCAN_INTERVAL,
    CONF_TEAM_LABEL,
    CONF_TEAM_NAME,
    CONF_TEAMTABLE,
    DEFAULT_MATCH_DAY_MINUTES,
    DEFAULT_PORTAL,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    MAX_INTERVAL_MINUTES,
    MIN_INTERVAL_MINUTES,
)
from .coordinator import goals_store, ranks_store

MAX_CLUB_RESULTS = 50
MIN_SEARCH_LENGTH = 2


class NuLigaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        return NuLigaOptionsFlow()

    def __init__(self) -> None:
        self._host = DEFAULT_PORTAL
        self._club = ""
        self._club_name = ""
        self._teams: dict[str, ClubTeam] = {}
        self._selected: ClubTeam | None = None
        self._candidates: dict[str, GroupTeam] = {}
        self._default_team = vol.UNDEFINED
        self._hits: dict[str, ClubHit] = {}

    def _api(self, host: str) -> NuLigaApi:
        """Client whose page parsing runs in the executor, not on the event loop."""
        return NuLigaApi(async_get_clientsession(self.hass), host, self.hass.async_add_executor_job)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Portal and club, given as a number or searched by name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = normalize_host(user_input[CONF_PORTAL])
            term = user_input[CONF_CLUB].strip()
            self._host = host
            if not valid_host(host) or not term:
                errors["base"] = "invalid_input"
            elif term.isdigit():
                errors = await self._load_club(term)
                if not errors:
                    return await self.async_step_team()
            elif len(term) < MIN_SEARCH_LENGTH:
                errors["base"] = "search_too_short"
            else:
                api = self._api(host)
                try:
                    hits = await api.search_clubs(term)
                except (NuLigaError, ParseError):
                    errors["base"] = "cannot_connect"
                else:
                    if not hits:
                        errors["base"] = "no_clubs_found"
                    elif len(hits) > MAX_CLUB_RESULTS:
                        errors["base"] = "too_many_clubs"
                    elif len(hits) == 1:
                        errors = await self._load_club(hits[0].club)
                        if not errors:
                            return await self.async_step_team()
                    else:
                        self._hits = {h.club: h for h in hits}
                        return await self.async_step_club()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PORTAL, default=self._host): str,
                    vol.Required(CONF_CLUB, default=self._club): str,
                }
            ),
            errors=errors,
        )

    async def _load_club(self, club: str) -> dict[str, str]:
        """Read a club's teams. Returns form errors, empty on success."""
        api = self._api(self._host)
        try:
            self._club_name, teams = await api.club_teams(club)
        except NuLigaError:
            return {"base": "cannot_connect"}
        except ParseError:
            return {"base": "club_not_found"}
        self._club = club
        self._teams = {f"{t.championship}|{t.group}|{t.label}": t for t in teams}
        return {}

    async def async_step_club(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Several clubs matched the name: choose one."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._load_club(user_input[CONF_CLUB])
            if not errors:
                return await self.async_step_team()
        options = [
            selector.SelectOptionDict(
                value=hit.club, label=f"{hit.name} ({hit.number})" if hit.number else hit.name
            )
            for hit in self._hits.values()
        ]
        return self.async_show_form(
            step_id="club",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_CLUB): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options, mode=selector.SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_team(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._selected = self._teams[user_input["team"]]
            api = self._api(self._host)
            try:
                group_teams = await api.group_teams(
                    self._selected.championship, self._selected.group
                )
            except (NuLigaError, ParseError):
                errors["base"] = "cannot_connect"
            else:
                own = [t for t in group_teams if t.name.startswith(self._club_name)]
                if len(own) == 1:
                    return await self._finish(own[0])
                self._candidates = {t.teamtable: t for t in (own or group_teams)}
                return await self.async_step_pick()
        options = [
            selector.SelectOptionDict(value=key, label=f"{team.label} – {team.league}")
            for key, team in self._teams.items()
        ]
        return self.async_show_form(
            step_id="team",
            data_schema=vol.Schema(
                {
                    vol.Required("team", default=self._default_team): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options, mode=selector.SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
            description_placeholders={"club": self._club_name},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Point the entry at the team's league of a new season (or another team)."""
        entry = self._get_reconfigure_entry()
        self._host, self._club = entry.data[CONF_PORTAL], entry.data[CONF_CLUB]
        api = self._api(self._host)
        try:
            self._club_name, teams = await api.club_teams(self._club)
        except (NuLigaError, ParseError):
            return self.async_abort(reason="cannot_connect")
        self._teams = {f"{t.championship}|{t.group}|{t.label}": t for t in teams}
        label = entry.data.get(CONF_TEAM_LABEL)
        self._default_team = next(
            (key for key, team in self._teams.items() if team.label == label), vol.UNDEFINED
        )
        return await self.async_step_team()

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Several teams of the club (or none by name) in one league: ask which one."""
        if user_input is not None:
            return await self._finish(self._candidates[user_input[CONF_TEAMTABLE]])
        options = [
            selector.SelectOptionDict(value=tt, label=team.name)
            for tt, team in self._candidates.items()
        ]
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TEAMTABLE): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options, mode=selector.SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def _finish(self, team: GroupTeam) -> ConfigFlowResult:
        assert self._selected is not None
        unique_id = f"{self._host}_{team.teamtable}"
        reconfiguring = self.source == SOURCE_RECONFIGURE
        if reconfiguring:
            current = self._get_reconfigure_entry()
            if any(
                e.unique_id == unique_id and e.entry_id != current.entry_id
                for e in self._async_current_entries(include_ignore=False)
            ):
                return self.async_abort(reason="already_configured")
        else:
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
        api = self._api(self._host)
        try:
            portrait = await api.team_portrait(
                team.teamtable, self._selected.championship, self._selected.group
            )
        except (NuLigaError, ParseError):
            return self.async_abort(reason="no_calendar")
        data = {
            CONF_PORTAL: self._host,
            CONF_CLUB: self._club,
            CONF_CHAMPIONSHIP: self._selected.championship,
            CONF_GROUP: self._selected.group,
            CONF_TEAMTABLE: team.teamtable,
            CONF_TEAM_NAME: team.name,
            CONF_TEAM_LABEL: self._selected.label,
            CONF_ICS_URL: portrait.ics_url,
        }
        title = f"{team.name} ({self._selected.label})"
        if reconfiguring:
            if (current.data[CONF_CHAMPIONSHIP], current.data[CONF_GROUP]) != (
                data[CONF_CHAMPIONSHIP],
                data[CONF_GROUP],
            ):
                # A new league starts from scratch: the remembered goals and
                # ranks belong to the old one.
                await goals_store(self.hass, current.entry_id).async_remove()
                await ranks_store(self.hass, current.entry_id).async_remove()
            elif current.data[CONF_TEAMTABLE] != data[CONF_TEAMTABLE]:
                # Another team of the same league: only the ranks are the old team's own.
                await ranks_store(self.hass, current.entry_id).async_remove()
            return self.async_update_reload_and_abort(
                current, unique_id=unique_id, title=title, data_updates=data
            )
        return self.async_create_entry(title=title, data=data)


def _minutes() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_INTERVAL_MINUTES,
            max=MAX_INTERVAL_MINUTES,
            step=1,
            unit_of_measurement="min",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


class NuLigaOptionsFlow(OptionsFlowWithReload):
    """How often the portal is asked, normally and on a match day."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={key: int(value) for key, value in user_input.items()}
            )
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_MINUTES),
                ): _minutes(),
                vol.Required(
                    CONF_MATCH_DAY_INTERVAL,
                    default=options.get(CONF_MATCH_DAY_INTERVAL, DEFAULT_MATCH_DAY_MINUTES),
                ): _minutes(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
