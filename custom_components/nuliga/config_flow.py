"""Set up a team: portal and club number, then pick the team."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import ClubTeam, GroupTeam, ParseError
from .client.api import NuLigaApi, NuLigaError, normalize_host, valid_host
from .const import (
    CONF_CHAMPIONSHIP,
    CONF_CLUB,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_PORTAL,
    CONF_TEAM_LABEL,
    CONF_TEAM_NAME,
    CONF_TEAMTABLE,
    DEFAULT_PORTAL,
    DOMAIN,
)


class NuLigaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host = DEFAULT_PORTAL
        self._club = ""
        self._club_name = ""
        self._teams: dict[str, ClubTeam] = {}
        self._selected: ClubTeam | None = None
        self._candidates: dict[str, GroupTeam] = {}
        self._default_team = vol.UNDEFINED

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = normalize_host(user_input[CONF_PORTAL])
            club = user_input[CONF_CLUB].strip()
            if not valid_host(host) or not club.isdigit():
                errors["base"] = "invalid_input"
            else:
                api = NuLigaApi(async_get_clientsession(self.hass), host)
                try:
                    self._club_name, teams = await api.club_teams(club)
                except NuLigaError:
                    errors["base"] = "cannot_connect"
                except ParseError:
                    errors["base"] = "club_not_found"
                else:
                    self._host, self._club = host, club
                    self._teams = {f"{t.championship}|{t.group}|{t.label}": t for t in teams}
                    return await self.async_step_team()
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

    async def async_step_team(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._selected = self._teams[user_input["team"]]
            api = NuLigaApi(async_get_clientsession(self.hass), self._host)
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
        api = NuLigaApi(async_get_clientsession(self.hass), self._host)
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
        api = NuLigaApi(async_get_clientsession(self.hass), self._host)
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
            return self.async_update_reload_and_abort(
                current, unique_id=unique_id, title=title, data_updates=data
            )
        return self.async_create_entry(title=title, data=data)
