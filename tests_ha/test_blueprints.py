import asyncio
import shutil
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.core import HomeAssistant, callback
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.nuliga.client.api import NuLigaError
from custom_components.nuliga.const import EVENT_MATCH_CHANGED

from .test_integration import entity_ids, refuse, setup

SOURCE = Path(__file__).parent.parent / "blueprints" / "automation" / "nuliga"
FILES = sorted(p.name for p in SOURCE.glob("*.yaml"))


@pytest.mark.parametrize("name", FILES)
def test_blueprint_is_valid(name: str) -> None:
    blueprint = Blueprint(
        load_yaml(str(SOURCE / name)), expected_domain="automation", schema=BLUEPRINT_SCHEMA
    )
    assert blueprint.name.startswith("nuLiga")
    assert "notify" in blueprint.inputs


def install(hass: HomeAssistant, tmp_path: Path) -> None:
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints" / "automation" / "nuliga"
    target.mkdir(parents=True)
    for path in SOURCE.glob("*.yaml"):
        shutil.copy(path, target / path.name)


def notify_action() -> list[dict]:
    return [{"event": "test_notify", "event_data": {"text": "{{ text }}"}}]


def collect(hass: HomeAssistant) -> list:
    seen: list = []
    hass.bus.async_listen("test_notify", callback(lambda e: seen.append(e.data)))
    return seen


async def use(hass: HomeAssistant, name: str, inputs: dict) -> None:
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": f"nuliga/{name}",
                    "input": {**inputs, "notify": notify_action()},
                }
            }
        },
    )
    await hass.async_block_till_done()


async def test_result_notification(hass: HomeAssistant, portal, tmp_path) -> None:
    entry = await setup(hass)
    install(hass, tmp_path)
    seen = collect(hass)
    await use(hass, "result_notification.yaml", {"team": entry.entry_id})

    event = {
        "change": "result",
        "number": 12,
        "home": "TuS Griesheim",
        "away": "TG Biblis",
        "score": "2:0",
        "goals": "22:18",
        "outcome": "win",
        "opponent": "TG Biblis",
        "team_is_home": True,
    }
    hass.bus.async_fire(EVENT_MATCH_CHANGED, {"entry_id": entry.entry_id, **event})
    # another team's result must be ignored
    hass.bus.async_fire(EVENT_MATCH_CHANGED, {"entry_id": "other", **event})
    # a schedule change is not a result
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED, {"entry_id": entry.entry_id, **event, "change": "added"}
    )
    await hass.async_block_till_done()
    assert [s["text"].split() for s in seen] == [["Win", "22:18", "against", "TG", "Biblis"]]

    seen.clear()
    no_goals = {k: v for k, v in event.items() if k != "goals"}
    hass.bus.async_fire(EVENT_MATCH_CHANGED, {"entry_id": entry.entry_id, **no_goals})
    await hass.async_block_till_done()
    assert " ".join(seen[0]["text"].split()) == "Win 2:0 against TG Biblis"


async def test_schedule_change_notification(hass: HomeAssistant, portal, tmp_path) -> None:
    entry = await setup(hass)
    install(hass, tmp_path)
    seen = collect(hass)
    await use(hass, "schedule_change_notification.yaml", {"team": entry.entry_id})

    base = {
        "entry_id": entry.entry_id,
        "number": 25,
        "home": "TG Eberstadt II",
        "away": "TuS Griesheim",
        "opponent": "TG Eberstadt II",
        "team_is_home": False,
        "start": "2026-12-06T11:00:00+01:00",
    }
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED,
        {**base, "change": "rescheduled", "previous_start": "2026-12-06T10:00:00+01:00"},
    )
    hass.bus.async_fire(EVENT_MATCH_CHANGED, {**base, "change": "cancelled"})
    hass.bus.async_fire(EVENT_MATCH_CHANGED, {**base, "change": "result", "score": "0:2"})
    await hass.async_block_till_done()
    texts = [" ".join(s["text"].split()) for s in seen]
    assert texts == [
        "Rescheduled: TG Eberstadt II against TuS Griesheim now 06.12. 11:00",
        "Cancelled: TG Eberstadt II against TuS Griesheim (06.12. 11:00)",
    ]


async def test_match_reminder(hass: HomeAssistant, tmp_path, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    attributes = {
        "opponent": "TG Eberstadt II",
        "home": False,
        "venue": "Hirtengrundhalle Eberstadt (18122)",
        "address": "Am Hirtengrund 14, 64297 Darmstadt",
    }
    sensor = "sensor.team_next_match"
    freezer.move_to("2026-12-06 08:00:00+01:00")  # 2 h before the 10:00 start
    hass.states.async_set(sensor, "2026-12-06T09:00:00+00:00", attributes)
    await use(hass, "match_reminder.yaml", {"next_match": sensor, "lead_time": 90})
    assert seen == []  # still too early

    freezer.move_to("2026-12-06 08:40:00+01:00")  # 80 minutes before
    async_fire_time_changed(hass)
    hass.states.async_set(sensor, "2026-12-06T09:00:00+00:00", {**attributes, "tick": 1})
    await hass.async_block_till_done()
    assert len(seen) == 1
    text = " ".join(seen[0]["text"].split())
    assert text == (
        "Away match against TG Eberstadt II at 10:00, "
        "Hirtengrundhalle Eberstadt (18122), Am Hirtengrund 14, 64297 Darmstadt."
    )

    hass.states.async_set(sensor, "2026-12-06T09:00:00+00:00", {**attributes, "tick": 2})
    await hass.async_block_till_done()
    assert len(seen) == 1  # fires once, not on every update

    # newer Home Assistant versions fail a test that leaves a template trigger running
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)


async def test_match_reminder_when_the_next_match_changes(
    hass: HomeAssistant, tmp_path, freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    freezer.move_to("2026-12-05 09:00:00+01:00")
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)  # Sunday 10:00
    await use(hass, "match_reminder.yaml", {"next_match": MATCH, "lead_time": 1440})
    await tick(hass, freezer, "2026-12-05 10:30:00+01:00")
    assert len(seen) == 1

    hass.states.async_set(MATCH, "2026-12-06T08:00:00+00:00", AWAY)  # moved to 9:00
    await settle(hass)
    assert len(seen) == 2 and "at 09:00" in seen[1]["text"]

    hass.states.async_set(MATCH, "2026-12-06T12:00:00+00:00", AWAY)  # 13:00: not yet due
    await settle(hass)
    assert len(seen) == 2
    await tick(hass, freezer, "2026-12-05 13:01:00+01:00")
    assert len(seen) == 3 and "at 13:00" in seen[2]["text"]

    # the match runs, then the sensor moves on to one that is within the lead time as well
    await tick(hass, freezer, "2026-12-06 13:01:00+01:00")
    hass.states.async_set(MATCH, "2026-12-07T09:00:00+00:00", AWAY)
    await settle(hass)
    assert len(seen) == 4  # once, although both triggers see it
    await stop(hass)


# --- time to leave -------------------------------------------------------------------

AWAY = {
    "opponent": "TG Eberstadt II",
    "home": False,
    "venue": "Hirtengrundhalle Eberstadt (18122)",
    "address": "Am Hirtengrund 14, 64297 Darmstadt",
}
MATCH = "sensor.team_next_match"


def fake_google(hass: HomeAssistant, minutes: int | None, fail: bool = False) -> list:
    """Stand in for the Google Maps Travel Time action and record its calls."""
    from homeassistant.core import ServiceCall, SupportsResponse
    from homeassistant.exceptions import HomeAssistantError

    calls: list = []

    async def handler(call: ServiceCall):
        calls.append(dict(call.data))
        if fail:
            raise HomeAssistantError("Routes API disabled")
        return {"routes": [{"duration": minutes * 60, "distance_meters": 30000}]}

    hass.services.async_register(
        "google_travel_time", "get_travel_times", handler, supports_response=SupportsResponse.ONLY
    )
    return calls


LEAVE = {
    "next_match": MATCH,
    "travel_time_entry": "abc123",
    "origin": "zone.home",
    "arrive_early": 30,
    "check_before": 180,
    "fallback_minutes": 45,
}


async def settle(hass: HomeAssistant) -> None:
    """Let pending work run. ``async_block_till_done`` would wait for a running delay."""
    for _ in range(20):
        await asyncio.sleep(0)


async def tick(hass: HomeAssistant, freezer, when: str) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass)
    await settle(hass)


async def stop(hass: HomeAssistant) -> None:
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)


async def test_leave_for_match_waits_until_the_time_to_leave(
    hass: HomeAssistant, tmp_path, freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    calls = fake_google(hass, 40)
    freezer.move_to("2026-12-06 06:00:00+01:00")  # 4 hours before the 10:00 start
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)
    await use(hass, "leave_for_match.yaml", LEAVE)
    assert calls == [] and seen == []  # too early to ask

    await tick(hass, freezer, "2026-12-06 07:30:00+01:00")  # inside the 3 hour window

    assert len(calls) == 1
    assert calls[0]["origin"] == "zone.home"
    assert calls[0]["destination"] == (
        "Hirtengrundhalle Eberstadt (18122), Am Hirtengrund 14, 64297 Darmstadt"
    )
    assert calls[0]["mode"] == "driving" and calls[0]["config_entry_id"] == "abc123"
    assert seen == []  # 40 min drive + 30 min early: leave at 08:50, not yet

    await tick(hass, freezer, "2026-12-06 08:49:00+01:00")
    assert seen == []
    await tick(hass, freezer, "2026-12-06 08:50:30+01:00")
    assert len(seen) == 1
    assert " ".join(seen[0]["text"].split()) == (
        "Leave at 08:50 for the match against TG Eberstadt II (10:00, "
        "Hirtengrundhalle Eberstadt (18122), Am Hirtengrund 14, 64297 Darmstadt). "
        "The drive takes about 40 minutes."
    )
    assert len(calls) == 1  # Google is asked once, not every minute
    await stop(hass)


async def test_leave_for_match_skips_home_matches(hass: HomeAssistant, tmp_path, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    calls = fake_google(hass, 40)
    freezer.move_to("2026-12-06 07:30:00+01:00")
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", {**AWAY, "home": True})
    await use(hass, "leave_for_match.yaml", LEAVE)
    await tick(hass, freezer, "2026-12-06 09:30:00+01:00")
    assert calls == [] and seen == []
    await stop(hass)


async def test_leave_for_match_uses_the_fallback_when_google_fails(
    hass: HomeAssistant, tmp_path, freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    calls = fake_google(hass, 0, fail=True)
    freezer.move_to("2026-12-06 06:00:00+01:00")
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)
    await use(hass, "leave_for_match.yaml", {**LEAVE, "fallback_minutes": 60})
    await tick(hass, freezer, "2026-12-06 07:30:00+01:00")
    await settle(hass)
    assert len(calls) == 1
    await tick(hass, freezer, "2026-12-06 08:30:30+01:00")  # 10:00 - 30 - 60 min
    assert len(seen) == 1
    assert "Leave at 08:30" in seen[0]["text"] and "about 60 minutes" in seen[0]["text"]
    await stop(hass)


async def test_leave_for_match_follows_a_rescheduled_match(
    hass: HomeAssistant, tmp_path, freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    fake_google(hass, 40)
    freezer.move_to("2026-12-06 06:00:00+01:00")
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)  # 10:00
    await use(hass, "leave_for_match.yaml", LEAVE)
    await tick(hass, freezer, "2026-12-06 07:30:00+01:00")
    await settle(hass)

    hass.states.async_set(MATCH, "2026-12-06T10:00:00+00:00", AWAY)  # moved to 11:00
    await settle(hass)
    await tick(hass, freezer, "2026-12-06 08:51:00+01:00")  # the old time to leave
    assert seen == []
    await tick(hass, freezer, "2026-12-06 09:50:30+01:00")  # 11:00 - 30 - 40 min
    assert len(seen) == 1 and "Leave at 09:50" in seen[0]["text"]
    await stop(hass)


async def leave_message_sent(hass: HomeAssistant, tmp_path, freezer) -> tuple[list, list]:
    """The message for the 10:00 match has been sent at 08:50."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    calls = fake_google(hass, 40)
    freezer.move_to("2026-12-06 06:00:00+01:00")
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)
    await use(hass, "leave_for_match.yaml", LEAVE)
    await tick(hass, freezer, "2026-12-06 07:30:00+01:00")
    await tick(hass, freezer, "2026-12-06 08:50:30+01:00")
    assert len(seen) == 1
    return seen, calls


async def test_leave_for_match_is_sent_once(hass: HomeAssistant, tmp_path, freezer) -> None:
    seen, calls = await leave_message_sent(hass, tmp_path, freezer)
    await tick(hass, freezer, "2026-12-06 09:15:00+01:00")
    hass.states.async_set(
        MATCH, "2026-12-06T09:00:00+00:00", {**AWAY, "previous_goals": "22:18"}
    )
    await settle(hass)
    assert len(seen) == 1 and len(calls) == 1

    hass.states.async_set(MATCH, "unavailable")
    await settle(hass)
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)
    await settle(hass)
    assert len(seen) == 1
    await stop(hass)


async def test_leave_for_match_reports_a_new_hall(hass: HomeAssistant, tmp_path, freezer) -> None:
    seen, _ = await leave_message_sent(hass, tmp_path, freezer)
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", {**AWAY, "venue": "Other hall"})
    await settle(hass)
    assert len(seen) == 2 and "Other hall" in seen[1]["text"]
    await stop(hass)


async def test_leave_for_match_is_sent_when_the_sensor_comes_back_late(
    hass: HomeAssistant, tmp_path, freezer
) -> None:
    """Never announced so far: a late message is better than none."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    install(hass, tmp_path)
    seen = collect(hass)
    fake_google(hass, 40)
    freezer.move_to("2026-12-06 09:15:00+01:00")
    hass.states.async_set(MATCH, "unavailable")
    await use(hass, "leave_for_match.yaml", LEAVE)
    hass.states.async_set(MATCH, "2026-12-06T09:00:00+00:00", AWAY)
    await settle(hass)
    assert len(seen) == 1
    await stop(hass)


# --- table changes -------------------------------------------------------------------


def table_event(entry_id: str, **change) -> dict:
    return {
        "entry_id": entry_id,
        "change": "table",
        "rank": 4,
        "previous_rank": 5,
        "places": 1,
        "points": "8:8",
        "previous_points": "6:8",
        "played": 8,
        "team_above": "TG Biblis",
        **change,
    }


async def test_table_change_notification(hass: HomeAssistant, portal, tmp_path) -> None:
    entry = await setup(hass)
    install(hass, tmp_path)
    seen = collect(hass)
    await use(hass, "table_change_notification.yaml", {"team": entry.entry_id})

    hass.bus.async_fire(EVENT_MATCH_CHANGED, table_event(entry.entry_id))
    hass.bus.async_fire(EVENT_MATCH_CHANGED, table_event("other"))  # another team
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED, table_event(entry.entry_id, change="result")  # not the table
    )
    # same place, more points: reported by default
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED,
        table_event(entry.entry_id, rank=4, previous_rank=4, places=0, points="10:8"),
    )
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED,
        table_event(entry.entry_id, rank=6, previous_rank=4, places=-2, points="10:8"),
    )
    await hass.async_block_till_done()
    assert [" ".join(s["text"].split()) for s in seen] == [
        "Up to place 4 (from 5), 8:8 points.",
        "Still place 4, 10:8 points.",
        "Down to place 6 (from 4), 10:8 points.",
    ]


async def test_table_change_only_when_the_place_changes(
    hass: HomeAssistant, portal, tmp_path
) -> None:
    entry = await setup(hass)
    install(hass, tmp_path)
    seen = collect(hass)
    await use(
        hass, "table_change_notification.yaml", {"team": entry.entry_id, "notify_on": "rank"}
    )
    hass.bus.async_fire(
        EVENT_MATCH_CHANGED, table_event(entry.entry_id, rank=5, previous_rank=5, places=0)
    )
    hass.bus.async_fire(EVENT_MATCH_CHANGED, table_event(entry.entry_id))
    await hass.async_block_till_done()
    assert len(seen) == 1 and "Up to place 4" in seen[0]["text"]


async def portal_problem(hass: HomeAssistant, tmp_path, inputs: dict | None = None):
    entry = await setup(hass)
    install(hass, tmp_path)
    seen = collect(hass)
    sensor = entity_ids(hass)["portal_problem"]
    await use(hass, "portal_problem_notification.yaml", {"sensor": sensor, **(inputs or {})})
    return entry.runtime_data, seen


async def test_portal_problem_notification(hass: HomeAssistant, portal, tmp_path, freezer) -> None:
    coordinator, seen = await portal_problem(hass, tmp_path)
    schedule, standings = refuse(coordinator)
    with schedule, standings:
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    texts = [" ".join(s["text"].split()) for s in seen]
    assert texts == [
        "nuLiga refuses requests for TuS Griesheim (männliche Jugend E) (results, table)."
        " Next attempt at 13:00."
    ]

    seen.clear()
    freezer.move_to("2026-12-02 13:01:00+01:00")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [" ".join(s["text"].split()) for s in seen] == [
        "nuLiga works again for TuS Griesheim (männliche Jugend E)."
    ]


async def test_portal_problem_notification_waits_and_skips_short_problems(
    hass: HomeAssistant, portal, tmp_path, freezer
) -> None:
    coordinator, seen = await portal_problem(hass, tmp_path, {"wait": {"minutes": 30}})
    with patch.object(coordinator.api, "meetings", side_effect=NuLigaError("cannot connect")):
        await coordinator.async_refresh()
    await settle(hass)
    assert seen == []  # not yet: it must last 30 minutes

    freezer.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await settle(hass)
    await coordinator.async_refresh()  # works again: a short problem is not worth a message
    await settle(hass)
    assert seen == []

    with patch.object(coordinator.api, "meetings", side_effect=NuLigaError("cannot connect")):
        await coordinator.async_refresh()
        await settle(hass)
        for _ in range(4):  # in steps: the trigger's own timer must see the time pass
            freezer.tick(timedelta(minutes=8))
            async_fire_time_changed(hass)
            await settle(hass)
    assert [" ".join(s["text"].split()) for s in seen] == [
        "nuLiga cannot be reached for TuS Griesheim (männliche Jugend E) (calendar)."
    ]
