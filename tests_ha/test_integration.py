import re
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nuliga.calendar import LeagueCalendar, _league_event
from custom_components.nuliga.client import Goals, ParseError, Result
from custom_components.nuliga.client.api import NuLigaBlocked, NuLigaError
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
    MAX_REPORTS_PER_REFRESH,
)

from .conftest import FIX, report_calls

ICS_BYTES = (FIX / "team_meetings.ics").read_bytes()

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
        "portal_problem",
        "last_result",
        "form",
        "match_change",
        "table_rank",
        "league",
        "league_week",
        "opponents",
        "refresh",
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
    freezer.move_to("2026-12-06 20:00:00+01:00")  # over: still today's match, not the next one
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    today = hass.states.get(ids["match_today"])
    assert today.state == "on"
    assert today.attributes["opponent"] == "TG Eberstadt II"
    assert today.attributes["start"].startswith("2026-12-06T10:00")


# --- goals from match reports --------------------------------------------------


async def test_goals_are_read_once_and_survive_restart(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    ids = entity_ids(hass)
    played = [
        r
        for r in entry.runtime_data.data.results
        if r.played and not r.walkover and "TuS Griesheim" in (r.home, r.away)
    ]
    assert len(played) == 6  # the seventh match was a walkover: it has no report
    assert report_calls(portal) == MAX_REPORTS_PER_REFRESH  # newest first, a few per refresh
    last = hass.states.get(ids["last_result"])
    assert last.attributes["goals"] == "22:18"  # the newest match is among them
    assert last.attributes["half_time"] == "8:6"
    assert "goal_difference" not in hass.states.get(ids["table_rank"]).attributes

    await entry.runtime_data.async_refresh()
    assert report_calls(portal) == len(played)  # the older ones follow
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


async def test_unreadable_reports_do_not_block_older_ones(hass: HomeAssistant, portal) -> None:
    broken: set[str] = set()

    async def report(self, report_id, championship, group):
        if len(broken) < MAX_REPORTS_PER_REFRESH:
            broken.add(report_id)  # the newest ones, asked for first
        if report_id in broken:
            raise ParseError("x")
        return Goals(22, 18)

    with patch("custom_components.nuliga.client.api.NuLigaApi.report_score", report):
        entry = await setup(hass)
        coordinator = entry.runtime_data
        assert len(broken) == MAX_REPORTS_PER_REFRESH and not coordinator.data.goals
        await coordinator.async_refresh()
        assert len(coordinator.data.goals) == 3  # the three older ones
        assert not broken & set(coordinator.data.goals)
        broken_before = set(broken)
        broken.clear()
        broken.update({"a", "b", "c"})  # the reports are readable now
        await coordinator.async_refresh()
        assert broken_before <= set(coordinator.data.goals)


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
    assert coordinator.data.results == first.results  # the old data stays
    assert coordinator.data.standings == first.standings
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not coordinator.data.errors
    assert events == []  # known results are not announced again


async def test_changes_missed_during_a_failure_are_announced_afterwards(
    hass: HomeAssistant, portal
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)
    results = list(coordinator.data.results)
    ours = next(i for i, r in enumerate(results) if not r.played and r.home == "TuS Griesheim")
    results[ours] = replace(results[ours], home_points=2, away_points=0)
    with patch.object(coordinator.api, "schedule", side_effect=NuLigaError("x")):
        await coordinator.async_refresh()
    with patch.object(coordinator.api, "schedule", return_value=results):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [(e.data["change"], e.data["number"]) for e in events] == [
        ("result", results[ours].number)
    ]


async def test_results_first_read_after_a_failed_start_are_not_announced(
    hass: HomeAssistant, portal
) -> None:
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.schedule", side_effect=NuLigaError("x")
    ):
        entry = await setup(hass)
    coordinator = entry.runtime_data
    assert coordinator.data.results is None
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.data.results
    assert events == []

    # a result that appears after that is news
    results = list(coordinator.data.results)
    ours = next(i for i, r in enumerate(results) if not r.played and r.home == "TuS Griesheim")
    results[ours] = replace(results[ours], home_points=2, away_points=0)
    with patch.object(coordinator.api, "schedule", return_value=results):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["number"] for e in events] == [results[ours].number]


async def test_calendar_failure_keeps_old_matches_and_reads_the_rest(
    hass: HomeAssistant, portal
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    first = coordinator.data
    rows = [replace(r, played=r.played + 1) for r in first.standings]
    with patch.object(
        coordinator.api, "meetings", side_effect=NuLigaError("x")
    ), patch.object(coordinator.api, "standings", return_value=rows):
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data.meetings == first.meetings
    assert coordinator.data.standings == rows
    assert coordinator.data.errors == {"calendar": "NuLigaError"}


async def test_first_calendar_failure_retries_the_setup(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.meetings", side_effect=NuLigaError("x")
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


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


async def test_table_change_fires_event(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    events = []
    hass.bus.async_listen(EVENT_MATCH_CHANGED, events.append)
    rows = list(coordinator.data.standings)

    # another team's points change: our place and points stay the same, so no event
    other = next(i for i, r in enumerate(rows) if r.team == "SV Erbach")
    rows[other] = replace(rows[other], points_for=rows[other].points_for + 2)
    with patch.object(coordinator.api, "standings", return_value=rows):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert events == []

    # we win: two points, and we pass TG Biblis
    rows = list(rows)  # the coordinator holds the previous list: do not change it in place
    mine = next(i for i, r in enumerate(rows) if r.team == "TuS Griesheim")
    biblis = next(i for i, r in enumerate(rows) if r.team == "TG Biblis")
    rows[mine] = replace(rows[mine], points_for=8, played=8, won=4, rank=4)
    rows[biblis] = replace(rows[biblis], rank=5)
    rows.sort(key=lambda r: r.rank)
    with patch.object(coordinator.api, "standings", return_value=rows):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["change"] for e in events] == ["table"]
    data = events[0].data
    assert (data["rank"], data["previous_rank"], data["places"]) == (4, 5, 1)
    assert data["points"] == "8:8" and data["previous_points"] == "6:8"
    assert data["played"] == 8 and data["team_above"] == "TG Eberstadt II"
    assert data["entry_id"] == entry.entry_id

    state = hass.states.get(entity_ids(hass)["match_change"])
    assert state.attributes["event_type"] == "table" and state.attributes["places"] == 1


# --- form, previous meeting, event entity --------------------------------------------


async def test_form_sensor(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    state = hass.states.get(entity_ids(hass)["form"])
    letters = state.state
    assert 1 <= len(letters) <= 5 and set(letters) <= set("WDL")
    attributes = state.attributes
    assert len(attributes["results"]) == len(letters)
    assert attributes["wins"] + attributes["draws"] + attributes["losses"] == len(letters)
    assert attributes["streak_type"] == attributes["results"][-1]
    assert 1 <= attributes["streak_length"] <= len(letters)
    matches = attributes["matches"]
    assert len(matches) == 7  # the whole season, not only the last five
    assert [m["outcome"] for m in matches][-len(letters):] == attributes["results"]
    assert all(m["opponent"] != "TuS Griesheim" and ":" in m["score"] for m in matches)
    # the rank table agrees: the record over the whole season is 3 wins and 4 losses
    played = [r for r in entry.runtime_data.data.results if r.played and "TuS Griesheim" in (r.home, r.away)]
    assert len(played) == 7  # includes a walkover (SV Erbach did not show up)


async def test_next_match_shows_the_first_round(hass: HomeAssistant, portal, freezer) -> None:
    entry = await setup(hass)
    await entry.runtime_data.async_refresh()  # reads the older match reports too
    ids = entity_ids(hass)
    coordinator = entry.runtime_data
    # first match against this opponent: nothing to show
    assert "previous_outcome" not in hass.states.get(ids["next_match"]).attributes

    opponent = "JSGmE Zwingenberg/Alsbach"
    return_game = sorted(
        (m for m in coordinator.data.meetings if m.involves(opponent)), key=lambda m: m.start
    )[1]
    freezer.move_to(return_game.start - timedelta(hours=1))
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    attributes = hass.states.get(ids["next_match"]).attributes
    assert attributes["opponent"] == opponent
    assert attributes["previous_outcome"] == "win"  # 2:0 at home in September
    assert attributes["previous_score"] == "2:0"
    assert attributes["previous_home"] is True
    assert attributes["previous_goals"] == "22:18"
    assert attributes["previous_date"].startswith("2026-09-13")


async def test_event_entity_reports_changes(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    entity_id = entity_ids(hass)["match_change"]
    assert hass.states.get(entity_id).state == "unknown"  # nothing has changed yet
    coordinator = entry.runtime_data

    results = list(coordinator.data.results)
    ours = next(i for i, r in enumerate(results) if not r.played and r.home == "TuS Griesheim")
    results[ours] = replace(results[ours], home_points=0, away_points=2, report_id="1")
    with patch.object(coordinator.api, "schedule", return_value=results):
        await coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state != "unknown"
    assert state.attributes["event_type"] == "result"
    assert state.attributes["outcome"] == "loss"
    assert state.attributes["opponent"] == results[ours].away
    assert state.attributes["event_types"] == ["added", "rescheduled", "cancelled", "result", "table"]
    assert "change" not in state.attributes and "entry_id" not in state.attributes


# --- options, league overview --------------------------------------------------


async def test_options_set_the_update_intervals(hass: HomeAssistant, portal, freezer) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(minutes=120)  # the default

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 60, "match_day_interval": 15}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval": 60, "match_day_interval": 15}
    await hass.async_block_till_done()  # the entry reloads with the new options

    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(minutes=60)  # no match today
    freezer.move_to("2026-12-06 08:00:00+01:00")  # the day of the match
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=15)
    freezer.move_to("2026-12-07 08:00:00+01:00")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=60)


async def test_match_day_never_polls_slower_than_normal(hass: HomeAssistant, portal, freezer) -> None:
    entry = await setup(hass)
    hass.config_entries.async_update_entry(
        entry, options={"scan_interval": 12, "match_day_interval": 20}
    )
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    freezer.move_to("2026-12-06 08:00:00+01:00")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=12)


async def test_intervals_saved_below_the_minimum_count_as_ten_minutes(
    hass: HomeAssistant, portal, freezer
) -> None:
    entry = await setup(hass)
    hass.config_entries.async_update_entry(entry, options={"scan_interval": 5, "match_day_interval": 5})
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=10)
    freezer.move_to("2026-12-06 08:00:00+01:00")  # the day of the match
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=10)


async def test_options_reject_intervals_below_ten_minutes(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = result["data_schema"]
    try:
        schema({"scan_interval": 5, "match_day_interval": 10})
    except Exception as error:  # voluptuous Invalid
        assert "scan_interval" in str(error) or "value must be at least" in str(error)
    else:
        raise AssertionError("an interval of 5 minutes was accepted")


async def test_table_gaps_and_rank_history(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    attributes = hass.states.get(entity_ids(hass)["table_rank"]).attributes
    assert attributes["points_to_leader"] == 6
    assert attributes["team_above"] == "TG Biblis" and attributes["points_to_above"] == 0
    assert attributes["team_below"].startswith("JSG Groß-Rohrheim")
    assert attributes["rank_history"] == [{"played": 7, "rank": 5}]
    assert "rank_change" not in attributes  # only one matchday seen so far

    # the next matchday: our team moves up. The history keeps both.
    coordinator = entry.runtime_data
    row = next(r for r in coordinator.data.standings if r.team == "TuS Griesheim")
    await coordinator._record_rank([replace(row, played=8, rank=4)])
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    attributes = hass.states.get(entity_ids(hass)["table_rank"]).attributes
    assert attributes["rank_history"] == [
        {"played": 7, "rank": 5},
        {"played": 8, "rank": 4},
    ]


async def test_rank_history_survives_a_restart(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    assert entry.runtime_data.rank_history == {7: 5}
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.rank_history == {7: 5}


async def test_league_week_sensor(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    state = hass.states.get(entity_ids(hass)["league_week"])
    assert state.state == "4"
    assert state.attributes["week_start"] == "2026-11-30"
    matches = state.attributes["matches"]
    assert [m["home"] for m in matches][:2] == ["TG Eberstadt II", "HC VfL Heppenheim"]
    ours = [m for m in matches if m["ours"]]
    assert len(ours) == 1 and ours[0]["away"] == "TuS Griesheim" and ours[0]["played"] is False
    assert all(m["points"] is None for m in matches)


async def test_league_calendar_lists_other_teams_too(hass: HomeAssistant, portal) -> None:
    from homeassistant.util import dt as dt_util

    await setup(hass)
    entity_id = entity_ids(hass)["league"]
    state = hass.states.get(entity_id)
    assert state is not None and state.state in {"on", "off"}
    assert state.attributes["message"]  # the next match of the league
    start = dt_util.parse_datetime("2026-12-06T00:00:00+01:00")
    end = dt_util.parse_datetime("2026-12-07T00:00:00+01:00")
    component = hass.data["calendar"].get_entity(entity_id)
    events = await component.async_get_events(hass, start, end)
    assert sorted(e.summary for e in events) == sorted(
        [
            "TG Eberstadt II – TuS Griesheim",
            "HC VfL Heppenheim – JSGmE Zwingenberg/Alsbach",
            "JSG Lorsch/Einhausen – SV Erbach",
            "JSG Groß-Rohrheim/Gernsheim – TG Biblis",
        ]
    )
    # a played match carries its result
    past = await component.async_get_events(
        hass,
        dt_util.parse_datetime("2026-09-01T00:00:00+02:00"),
        dt_util.parse_datetime("2026-12-01T00:00:00+01:00"),
    )
    assert past and any("League points" in (e.description or "") for e in past)


# --- refresh button, diagnostics, league change ---------------------------------


async def test_league_calendar_names_goals_a_result(hass: HomeAssistant, portal) -> None:
    result = Result(1, dt_util.now(), "", "A", "B", 32, 30)
    assert "Result 32:30" in _league_event(result, {}).description
    points = replace(result, home_points=2, away_points=0)
    assert "League points 2:0" in _league_event(points, {}).description


async def test_refresh_button_fetches_again(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    button = entity_ids(hass)["refresh"]
    with patch(
        "custom_components.nuliga.coordinator.NuLigaCoordinator._async_update_data",
        wraps=None,
    ) as update:
        update.return_value = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.data
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await hass.async_block_till_done()
    assert update.called


async def test_diagnostics_hide_the_calendar_link(hass: HomeAssistant, portal) -> None:
    from custom_components.nuliga.diagnostics import async_get_config_entry_diagnostics

    entry = await setup(hass)
    info = await async_get_config_entry_diagnostics(hass, entry)
    assert info["entry"][CONF_ICS_URL] == "**REDACTED**"
    assert "token=" not in str(info)
    assert info["counts"]["meetings"] > 0


async def test_new_league_forgets_old_ranks(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    coordinator.rank_history[99] = 1  # a rank from the old league
    await coordinator._rank_store.async_save({"99": 1})
    result = await entry.start_reconfigure_flow(hass)
    options = result["data_schema"].schema["team"].config["options"]
    other = next(o["value"] for o in options if o["value"].endswith("|männliche Jugend E II"))
    await hass.config_entries.flow.async_configure(result["flow_id"], {"team": other})
    await hass.async_block_till_done()
    fresh = entry.runtime_data
    assert fresh is not coordinator
    assert 99 not in fresh.rank_history


async def test_another_team_of_the_league_forgets_only_the_ranks(
    hass: HomeAssistant, portal
) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    # the entry points at another team of the league the flow will choose
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_TEAMTABLE: "1"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    goals = set(coordinator.data.goals)
    assert goals
    await coordinator._rank_store.async_save({"99": 1})
    result = await entry.start_reconfigure_flow(hass)
    options = result["data_schema"].schema["team"].config["options"]
    same = next(o["value"] for o in options if o["value"].endswith("|492433|männliche Jugend E"))
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_CHAMPIONSHIP: same.split("|")[0]}
    )
    await hass.config_entries.flow.async_configure(result["flow_id"], {"team": same})
    await hass.async_block_till_done()
    assert entry.data[CONF_TEAMTABLE] == "2237065"
    assert 99 not in entry.runtime_data.rank_history
    assert goals <= set(entry.runtime_data.data.goals)


async def test_void_matches_are_not_in_the_league_calendar(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    calendar = LeagueCalendar(coordinator)
    first = calendar.event
    coordinator.data.results = [
        replace(r, status="ZH") if f"league-{r.number}" == first.uid else r
        for r in coordinator.data.results
    ]
    assert calendar.event.uid != first.uid
    start = dt_util.now()
    events = await calendar.async_get_events(hass, start, start + timedelta(days=200))
    assert events and first.uid not in {e.uid for e in events}


async def test_opponents_sensor(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    state = hass.states.get(entity_ids(hass)["opponents"])
    rows = state.attributes["opponents"]
    data = entry.runtime_data.data
    mine = [r for r in data.results if "TuS Griesheim" in (r.home, r.away)]
    assert len(rows) == len({r.away if r.home == "TuS Griesheim" else r.home for r in mine})
    legs = [leg for row in rows for leg in (row["first"], row["second"]) if leg]
    assert len(legs) == len(mine)
    assert int(state.state) == sum(1 for leg in legs if leg["outcome"] == "open")
    assert sum(1 for leg in legs if leg["outcome"] != "open") == 7
    assert [row["rank"] for row in rows] == sorted(row["rank"] for row in rows)
    for row in rows:
        first, second = row["first"], row["second"]
        if first and second and first["date"] and second["date"]:
            assert first["date"] <= second["date"]


# --- portal refusal (HTTP 403) -----------------------------------------------------


def blocked_issue(hass: HomeAssistant, entry: MockConfigEntry):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"portal_blocked_{entry.entry_id}")


def refuse(coordinator):
    return patch.object(
        coordinator.api, "schedule", side_effect=NuLigaBlocked("HTTP 403")
    ), patch.object(coordinator.api, "standings", side_effect=NuLigaBlocked("HTTP 403"))


async def test_refusal_pauses_the_league_pages_and_raises_a_repair(
    hass: HomeAssistant, portal, freezer
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    assert blocked_issue(hass, entry) is None
    schedule, standings = refuse(coordinator)
    with schedule, standings:
        await coordinator.async_refresh()
    assert coordinator.last_update_success  # the calendar still came through
    assert set(coordinator.data.errors) == {"results", "standings"}
    issue = blocked_issue(hass, entry)
    assert issue is not None and issue.translation_key == "portal_blocked"
    assert issue.translation_placeholders["portal"] == "hhv-handball.liga.nu"
    assert issue.translation_placeholders["retry"] == "2026-12-02 13:00"
    assert issue.translation_placeholders["issues_url"].startswith("https://github.com/")
    assert hass.states.get(entity_ids(hass)["table_rank"]).state == "5"  # the old data

    # While waiting, only the calendar is asked.
    freezer.move_to("2026-12-02 12:59:00+01:00")
    with patch.object(coordinator.api, "schedule") as schedule, patch.object(
        coordinator.api, "standings"
    ) as standings, patch.object(coordinator.api, "report_score") as reports:
        await coordinator.async_refresh()
    assert not schedule.called and not standings.called and not reports.called
    assert coordinator.last_update_success
    assert blocked_issue(hass, entry) is not None

    # After the wait the portal answers again: data and repair are back to normal.
    freezer.move_to("2026-12-02 13:01:00+01:00")
    await coordinator.async_refresh()
    assert coordinator.data.standings and coordinator.data.results
    assert not coordinator.data.errors
    assert coordinator.blocked_until is None
    assert blocked_issue(hass, entry) is None
    assert hass.states.get(entity_ids(hass)["table_rank"]).state == "5"


async def test_the_wait_doubles_with_every_refusal(hass: HomeAssistant, portal, freezer) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    waits = []
    for when in ("2026-12-02 12:00:00+01:00", "2026-12-02 13:01:00+01:00", "2026-12-02 15:02:00+01:00"):
        freezer.move_to(when)
        schedule, standings = refuse(coordinator)
        with schedule, standings:
            await coordinator.async_refresh()
        waits.append(coordinator.blocked_until - dt_util.utcnow())
    assert waits == [timedelta(hours=1), timedelta(hours=2), timedelta(hours=4)]


async def test_the_wait_is_at_most_a_day(hass: HomeAssistant, portal, freezer) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    for _ in range(8):
        if coordinator.blocked_until is not None:
            freezer.move_to(coordinator.blocked_until + timedelta(minutes=1))
        schedule, standings = refuse(coordinator)
        with schedule, standings:
            await coordinator.async_refresh()
    assert coordinator.blocked_until - dt_util.utcnow() == timedelta(hours=24)


async def test_refused_report_stops_reading_reports(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.report_score",
        side_effect=NuLigaBlocked("HTTP 403"),
    ) as reports:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert reports.call_count == 1
    data = entry.runtime_data.data
    assert data.standings and data.results  # the league pages came through first
    assert data.errors == {"goals": "1 reports unavailable"}
    assert blocked_issue(hass, entry) is not None


async def test_refused_calendar_keeps_old_data_and_raises_a_repair(
    hass: HomeAssistant, portal
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    with patch.object(
        coordinator.api, "meetings", side_effect=NuLigaBlocked("HTTP 403")
    ), patch.object(coordinator.api, "report_score") as reports:
        await coordinator.async_refresh()
    assert not reports.called  # refused: do not ask for more
    assert coordinator.last_update_success and coordinator.data.meetings
    assert blocked_issue(hass, entry) is not None


async def test_a_real_403_from_the_portal_is_recognised(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    portal.clear_requests()
    portal.get(re.compile(r"https://hhv-handball\.liga\.nu/.*groupPage\?"), status=403)
    portal.get(re.compile(r"https://hhv-handball\.liga\.nu/.*getTeamMeetingsWebcal\?"), content=ICS_BYTES)
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert set(coordinator.data.errors) == {"results", "standings"}
    assert blocked_issue(hass, entry) is not None
    sent = next(call for call in portal.mock_calls if "groupPage" in str(call[1]))
    assert sent[3]["User-Agent"].startswith("ha-nuliga/")


async def test_unloading_removes_the_refusal_repair(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    schedule, standings = refuse(entry.runtime_data)
    with schedule, standings:
        await entry.runtime_data.async_refresh()
    assert blocked_issue(hass, entry) is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert blocked_issue(hass, entry) is None


async def test_refused_reports_wait_longer_each_time_without_the_league_pages(
    hass: HomeAssistant, portal, freezer
) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    target = "custom_components.nuliga.client.api.NuLigaApi.report_score"
    waits = []
    with patch(target, side_effect=NuLigaBlocked("HTTP 403")) as reports:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data
        waits.append(coordinator.reports_blocked_until - dt_util.utcnow())
        assert blocked_issue(hass, entry).translation_key == "reports_blocked"

        await coordinator.async_refresh()  # during the wait: league pages yes, reports no
        assert reports.call_count == 1
        assert "results" not in coordinator.data.errors and coordinator.blocked_until is None
        assert hass.states.get(entity_ids(hass)["portal_problem"]).state == "on"

        for _ in range(6):
            freezer.move_to(coordinator.reports_blocked_until + timedelta(minutes=1))
            await coordinator.async_refresh()
            waits.append(coordinator.reports_blocked_until - dt_util.utcnow())
            assert "results" not in coordinator.data.errors
    assert waits == [timedelta(hours=h) for h in (1, 2, 4, 8, 16, 24, 24)]

    freezer.move_to(coordinator.reports_blocked_until + timedelta(minutes=1))
    await coordinator.async_refresh()  # answered again
    assert coordinator.data.goals and coordinator.reports_blocked_until is None
    assert blocked_issue(hass, entry) is None
    assert hass.states.get(entity_ids(hass)["portal_problem"]).state == "off"


async def test_unexpected_calendar_content_keeps_the_old_data(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    before = coordinator.data.meetings
    portal.clear_requests()
    portal.get(re.compile(r".*groupPage\?"), text=(FIX / "group_page.html").read_text())
    portal.get(
        re.compile(r".*getTeamMeetingsWebcal\?"), content=ICS_BYTES.replace(b"DTSTART", b"X-START")
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data.meetings == before
    state = hass.states.get(entity_ids(hass)["portal_problem"])
    assert state.state == "on" and state.attributes["failed"] == ["calendar"]


async def test_removing_a_team_deletes_its_stored_data(
    hass: HomeAssistant, portal, hass_storage
) -> None:
    entry = await setup(hass)
    keys = {f"{DOMAIN}.{entry.entry_id}.{name}" for name in ("goals", "ranks")}
    assert keys <= set(hass_storage)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not keys & set(hass_storage)


async def test_removing_a_team_whose_setup_was_refused_deletes_the_repair(
    hass: HomeAssistant, portal
) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.meetings",
        side_effect=NuLigaBlocked("HTTP 403"),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert blocked_issue(hass, entry) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert blocked_issue(hass, entry) is None


# --- portal problem sensor --------------------------------------------------------


async def test_portal_problem_is_off_while_everything_works(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    state = hass.states.get(entity_ids(hass)["portal_problem"])
    assert state.state == "off"
    assert state.attributes["device_class"] == "problem"
    assert state.attributes["failed"] == [] and state.attributes["reason"] is None


async def test_portal_problem_names_a_refusal_and_the_next_attempt(
    hass: HomeAssistant, portal, freezer
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    schedule, standings = refuse(coordinator)
    with schedule, standings:
        await coordinator.async_refresh()
    state = hass.states.get(entity_ids(hass)["portal_problem"])
    assert state.state == "on"
    assert state.attributes["failed"] == ["results", "table"]
    assert state.attributes["reason"] == "refused"
    assert state.attributes["next_attempt"] == coordinator.blocked_until.isoformat()

    freezer.move_to("2026-12-02 13:01:00+01:00")
    await coordinator.async_refresh()
    assert hass.states.get(entity_ids(hass)["portal_problem"]).state == "off"


async def test_portal_problem_is_on_while_the_old_calendar_is_shown(
    hass: HomeAssistant, portal
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    with patch.object(coordinator.api, "meetings", side_effect=NuLigaError("cannot connect")):
        await coordinator.async_refresh()
    ids = entity_ids(hass)
    assert hass.states.get(ids["next_match"]).state.startswith("2026-12-06T09:00")
    state = hass.states.get(ids["portal_problem"])
    assert state.state == "on"
    assert state.attributes["failed"] == ["calendar"]
    assert state.attributes["reason"] == "unreachable"


async def test_portal_problem_reports_an_unreadable_table(hass: HomeAssistant, portal) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    with patch.object(coordinator.api, "standings", side_effect=ParseError("layout")):
        await coordinator.async_refresh()
    state = hass.states.get(entity_ids(hass)["portal_problem"])
    assert state.state == "on"
    assert state.attributes["failed"] == ["table"]
    assert state.attributes["reason"] == "unreadable"


async def test_portal_problem_ignores_a_single_missing_report(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.report_score", side_effect=NuLigaError("x")
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get(entity_ids(hass)["portal_problem"]).state == "off"


async def test_portal_problem_reports_refused_reports(hass: HomeAssistant, portal) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.nuliga.client.api.NuLigaApi.report_score",
        side_effect=NuLigaBlocked("HTTP 403"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    state = hass.states.get(entity_ids(hass)["portal_problem"])
    assert state.state == "on"
    assert state.attributes["failed"] == ["reports"] and state.attributes["reason"] == "refused"
