import shutil
from pathlib import Path

import pytest
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.core import HomeAssistant, callback
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.nuliga.const import EVENT_MATCH_CHANGED

from .test_integration import setup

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
