from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nuliga.const import (
    CONF_CHAMPIONSHIP,
    CONF_CLUB,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_PORTAL,
    CONF_TEAM_NAME,
    CONF_TEAMTABLE,
    DOMAIN,
    EVENT_MATCH_CHANGED,
)

ICS = "https://hhv-handball.liga.nu/cgi-bin/WebObjects/nuLigaHBDE.woa/wa/getTeamMeetingsWebcal?teamid=1&token=T"


def make_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="TuS Griesheim (männliche Jugend E)",
        unique_id="hhv-handball.liga.nu_2237065",
        data={
            CONF_PORTAL: "hhv-handball.liga.nu",
            CONF_CLUB: "69708",
            CONF_CHAMPIONSHIP: "Darmstadt 26/27",
            CONF_GROUP: "492433",
            CONF_TEAMTABLE: "2237065",
            CONF_TEAM_NAME: "TuS Griesheim",
            CONF_ICS_URL: ICS,
        },
    )


async def test_config_flow(hass: HomeAssistant, portal) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"portal": "https://hhv-handball.liga.nu/", "club": "69708"}
    )
    assert result["step_id"] == "team"
    key = next(
        o["value"]
        for o in result["data_schema"].schema["team"].config["options"]
        if o["label"].startswith("männliche Jugend E –")
    )
    with patch("custom_components.nuliga.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"team": key})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_GROUP] == "492433" and data[CONF_TEAMTABLE] == "2237065"
    assert data[CONF_TEAM_NAME] == "TuS Griesheim"
    assert data[CONF_ICS_URL].startswith("https://hhv-handball.liga.nu/")


async def test_config_flow_rejects_foreign_portal(hass: HomeAssistant, portal) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"portal": "evil.example.com", "club": "69708"}
    )
    assert result["errors"] == {"base": "invalid_input"}


async def test_entities(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    ids = {e.translation_key: e.entity_id for e in registry.entities.values()}
    assert set(ids) == {"matches", "next_match", "last_result", "table_rank"}

    rank = hass.states.get(ids["table_rank"])
    assert rank.state == "5"
    assert rank.attributes["won"] == 3 and rank.attributes["lost"] == 4

    last = hass.states.get(ids["last_result"])
    assert last.state in {"win", "draw", "loss"}
    assert ":" in last.attributes["score"]

    nxt = hass.states.get(ids["next_match"])
    assert nxt.state not in {"unknown", "unavailable"} or nxt.attributes == {}
    if nxt.attributes:
        assert nxt.attributes["opponent"] != "TuS Griesheim"

    calendar = hass.states.get(ids["matches"])
    assert calendar is not None


async def test_change_event_and_html_failure_keeps_calendar(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    first = coordinator.data
    assert first.results and first.standings and not first.errors

    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)

    # The league pages fail, the calendar still works: calendar entities stay available.
    from custom_components.nuliga.client.api import NuLigaError

    with patch.object(coordinator.api, "schedule", side_effect=NuLigaError("x")), patch.object(
        coordinator.api, "standings", side_effect=NuLigaError("x")
    ):
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert set(coordinator.data.errors) == {"results", "standings"}
    assert len(coordinator.data.meetings) == len(first.meetings)
    assert events == []


async def test_new_result_fires_event(hass: HomeAssistant, portal) -> None:
    from dataclasses import replace

    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)

    results = list(coordinator.data.results)
    index = next(i for i, r in enumerate(results) if not r.played)
    results[index] = replace(results[index], home_points=2, away_points=0)
    with patch.object(coordinator.api, "schedule", return_value=results):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["change"] for e in events] == ["result"]
    assert events[0].data["score"] == "2:0"
    assert events[0].data["entry_id"] == entry.entry_id
