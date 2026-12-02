from dataclasses import replace
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nuliga.client.api import NuLigaError
from custom_components.nuliga.const import (
    CONF_CHAMPIONSHIP,
    CONF_CLUB,
    CONF_GROUP,
    CONF_ICS_URL,
    CONF_PORTAL,
    CONF_TEAM_LABEL,
    CONF_TEAM_NAME,
    CONF_TEAMTABLE,
    DOMAIN,
    EVENT_MATCH_CHANGED,
)

from .conftest import report_calls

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
            CONF_TEAM_LABEL: "männliche Jugend E",
            CONF_ICS_URL: ICS,
        },
    )


async def setup(hass: HomeAssistant) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def entity_ids(hass: HomeAssistant) -> dict[str, str]:
    return {e.translation_key: e.entity_id for e in er.async_get(hass).entities.values()}


# --- config flow -------------------------------------------------------------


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
    assert data[CONF_TEAM_LABEL] == "männliche Jugend E"
    assert data[CONF_ICS_URL].startswith("https://hhv-handball.liga.nu/")


async def start(hass: HomeAssistant, term: str, portal_name: str = "hhv-handball.liga.nu"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"portal": portal_name, "club": term}
    )


async def test_club_search_single_match_goes_straight_to_teams(hass: HomeAssistant, portal) -> None:
    result = await start(hass, "Griesheim")
    assert result["step_id"] == "team"
    assert any(
        "männliche Jugend E" in o["label"]
        for o in result["data_schema"].schema["team"].config["options"]
    )


async def test_club_search_several_matches_asks_which(hass: HomeAssistant, portal) -> None:
    result = await start(hass, "TG")
    assert result["step_id"] == "club"
    options = result["data_schema"].schema["club"].config["options"]
    assert len(options) == 24
    assert any(o["label"] == "TG Biblis (18107)" for o in options)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"club": options[0]["value"]}
    )
    assert result["step_id"] == "team"


async def test_club_search_errors(hass: HomeAssistant, portal) -> None:
    assert (await start(hass, "zzzzqq"))["errors"] == {"base": "no_clubs_found"}
    assert (await start(hass, "T"))["errors"] == {"base": "search_too_short"}


async def test_config_flow_rejects_foreign_portal(hass: HomeAssistant, portal) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"portal": "evil.example.com", "club": "69708"}
    )
    assert result["errors"] == {"base": "invalid_input"}


async def test_reconfigure_for_new_season(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "team"
    options = result["data_schema"].schema["team"].config["options"]
    # the same team is preselected
    default = next(k for k in result["data_schema"].schema if k == "team").default()
    assert default.endswith("|männliche Jugend E")
    other = next(o["value"] for o in options if o["value"].endswith("|männliche Jugend E II"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"team": other})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_GROUP] == "492349"
    assert entry.data[CONF_TEAM_LABEL] == "männliche Jugend E II"
    assert entry.title.endswith("(männliche Jugend E II)")


# --- entities ----------------------------------------------------------------


async def test_entities(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    ids = entity_ids(hass)
    assert set(ids) == {
        "matches",
        "next_match",
        "countdown",
        "match_today",
        "last_result",
        "table_rank",
    }

    nxt = hass.states.get(ids["next_match"])
    assert nxt.state.startswith("2026-12-06T09:00")  # 10:00 local, UTC state
    assert nxt.attributes["opponent"] == "TG Eberstadt II"
    assert nxt.attributes["home"] is False

    countdown = hass.states.get(ids["countdown"])
    assert float(countdown.state) == 5640  # 3 days 22 hours
    assert hass.states.get(ids["match_today"]).state == "off"

    rank = hass.states.get(ids["table_rank"])
    assert rank.state == "5"
    assert rank.attributes["won"] == 3 and rank.attributes["lost"] == 4
    assert len(rank.attributes["table"]) == rank.attributes["teams"] == 8
    assert rank.attributes["table"][4]["team"] == "TuS Griesheim"

    last = hass.states.get(ids["last_result"])
    assert last.state in {"win", "draw", "loss"}


async def test_match_today_and_countdown(hass: HomeAssistant, portal, freezer) -> None:
    await setup(hass)
    ids = entity_ids(hass)
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    freezer.move_to("2026-12-06 08:00:00+01:00")
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    assert hass.states.get(ids["match_today"]).state == "on"
    assert hass.states.get(ids["match_today"]).attributes["opponent"] == "TG Eberstadt II"
    assert float(hass.states.get(ids["countdown"]).state) == 120
    freezer.move_to("2026-12-06 10:20:00+01:00")  # match running
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    assert hass.states.get(ids["match_today"]).state == "on"
    assert float(hass.states.get(ids["countdown"]).state) == 0


# --- goals from match reports --------------------------------------------------


async def test_goals_are_read_once_and_survive_restart(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    ids = entity_ids(hass)
    played = [
        r
        for r in entry.runtime_data.data.results
        if r.played and "TuS Griesheim" in (r.home, r.away)
    ]
    assert report_calls(portal) == len(played)

    last = hass.states.get(ids["last_result"])
    assert last.attributes["goals"] == "22:18"
    assert last.attributes["half_time"] == "8:6"
    table = hass.states.get(ids["table_rank"])
    assert table.attributes["goals_for"] + table.attributes["goals_against"] == 40 * len(played)
    assert table.attributes["goal_difference"] == (
        table.attributes["goals_for"] - table.attributes["goals_against"]
    )

    await entry.runtime_data.async_refresh()
    assert report_calls(portal) == len(played)  # cached, nothing fetched again

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert report_calls(portal) == len(played)  # loaded from storage after a restart


async def test_failed_report_is_not_fatal(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.report_score", side_effect=NuLigaError("x")
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    data = entry.runtime_data.data
    assert "goals" in data.errors and not data.goals
    ids = entity_ids(hass)
    assert hass.states.get(ids["last_result"]).state in {"win", "draw", "loss"}
    assert "goal_difference" not in hass.states.get(ids["table_rank"]).attributes


# --- repair issue ---------------------------------------------------------------


async def test_season_end_creates_and_clears_repair_issue(
    hass: HomeAssistant, portal, freezer
) -> None:
    freezer.move_to("2027-08-01 12:00:00+02:00")
    entry = await setup(hass)
    issue_id = f"season_ended_{entry.entry_id}"
    registry = ir.async_get(hass)
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "season_ended"
    assert hass.states.get(entity_ids(hass)["next_match"]).state == "unknown"

    freezer.move_to("2026-12-02 12:00:00+01:00")
    await entry.runtime_data.async_refresh()
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_no_issue_during_season(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"season_ended_{entry.entry_id}") is None


# --- resilience and events --------------------------------------------------------


async def test_html_failure_keeps_calendar(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    first = coordinator.data
    assert first.results and first.standings and not first.errors
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)
    with patch.object(coordinator.api, "schedule", side_effect=NuLigaError("x")), patch.object(
        coordinator.api, "standings", side_effect=NuLigaError("x")
    ):
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert set(coordinator.data.errors) == {"results", "standings"}
    assert len(coordinator.data.meetings) == len(first.meetings)
    assert events == []


async def test_new_result_fires_event(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)
    results = list(coordinator.data.results)
    foreign = next(i for i, r in enumerate(results) if not r.played and "TuS Griesheim" not in (r.home, r.away))
    ours = next(i for i, r in enumerate(results) if not r.played and r.home == "TuS Griesheim")
    results[foreign] = replace(results[foreign], home_points=1, away_points=1)
    results[ours] = replace(results[ours], home_points=2, away_points=0, report_id="1")
    with patch.object(coordinator.api, "schedule", return_value=results):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["change"] for e in events] == ["result"]
    assert events[0].data["score"] == "2:0"
    assert events[0].data["outcome"] == "win"
    assert events[0].data["team_is_home"] is True
    assert events[0].data["opponent"] == results[ours].away
    assert events[0].data["goals"] == "22:18"  # report read in the same refresh
    assert events[0].data["entry_id"] == entry.entry_id
