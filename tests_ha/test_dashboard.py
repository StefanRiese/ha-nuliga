"""The dashboard example in docs/ must keep working with the real entities."""

import re
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.util.yaml import load_yaml

from .test_integration import entity_ids, setup

DASHBOARD = Path(__file__).parent.parent / "docs" / "dashboard.yaml"
PREFIX = "tus_griesheim_mannliche_jugend_e"


def cards() -> list[dict]:
    view = load_yaml(str(DASHBOARD))["views"][0]
    found = []
    for card in view["cards"]:
        found.extend(card.get("cards", [card]))
    return found


def test_dashboard_file_is_well_formed() -> None:
    data = load_yaml(str(DASHBOARD))
    assert data["title"] and data["views"][0]["path"] == "handball"
    assert {c["type"] for c in cards()} == {"tile", "markdown", "calendar", "logbook"}


async def test_every_entity_in_the_dashboard_exists(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    text = DASHBOARD.read_text(encoding="utf-8")
    mentioned = set(re.findall(r"\b(?:sensor|binary_sensor|calendar|event)\.%s_\w+" % PREFIX, text))
    assert len(mentioned) == 10
    existing = {state.entity_id for state in hass.states.async_all()}
    assert mentioned <= existing, mentioned - existing
    # nothing is missing, except the league calendar (a month view of every team is
    # too busy) and the diagnostic entities: the refresh button and the portal problem
    assert {e for e in entity_ids(hass) if e not in ("league", "refresh", "portal_problem")} == {
        e for e in entity_ids(hass) if entity_ids(hass)[e] in mentioned
    }


async def test_markdown_cards_render(hass: HomeAssistant, portal) -> None:
    await setup(hass)
    rendered = {
        card["title"]: Template(card["content"], hass).async_render(parse_result=False).strip()
        for card in cards()
        if card["type"] == "markdown"
    }
    assert set(rendered) == {"Next match", "Form", "Table", "Opponents", "League this week"}

    assert "Away** against **TG Eberstadt II" in rendered["Next match"]
    assert "Sunday, 06.12. at 10:00" in rendered["Next match"]
    assert "Hirtengrundhalle Eberstadt" in rendered["Next match"]

    form = rendered["Form"]
    lines = [line for line in form.splitlines() if line.strip()]
    assert lines and all(line[0] in "🟢🟡🔴" for line in lines)
    assert all(" vs " in line or " @ " in line for line in lines)
    assert all(":" in line.split("**")[1] for line in lines)  # the score in bold

    lines = rendered["Table"].splitlines()
    assert lines[0].startswith("| # | Team") and lines[1].startswith("|--:|")
    rows = [line for line in lines[2:] if line.startswith("|")]
    assert len(rows) == 8
    assert "Points to the leader: 6, to TG Biblis: 0, ahead of JSG Groß-Rohrheim" in rendered["Table"]
    assert "since the last matchday" not in rendered["Table"]  # only one matchday seen
    assert "**TuS Griesheim**" in rows[4] and rows[4].startswith("| 5 |")  # only our row is bold
    assert sum("**" in row for row in rows) == 1

    lines = rendered["Opponents"].splitlines()
    assert lines[0].startswith("| # | Opponent") and lines[1].startswith("|--:|")
    rows = [line for line in lines[2:] if line.startswith("|")]
    assert len(rows) == 7  # one row per opponent, in table order
    assert rows[0].startswith("| 1 | JSG Lorsch/Einhausen | 🔴 A ") and rows[0].endswith("| ⚪ H open |")
    assert rows[-1].startswith("| 8 | SV Erbach | 🔴 H ") and "| 🟢 A " in rows[-1]

    week = [line for line in rendered["League this week"].splitlines() if line.startswith("- ")]
    assert len(week) == 4
    assert week[0] == "- 06.12. 10:00 **TG Eberstadt II – TuS Griesheim**"
    assert sum("**" in line for line in week) == 1  # only our match is bold


async def test_next_match_card_shows_the_first_round(hass: HomeAssistant, portal, freezer) -> None:
    from datetime import timedelta

    entry = await setup(hass)
    await entry.runtime_data.async_refresh()  # reads the older match reports too
    opponent = "JSGmE Zwingenberg/Alsbach"
    return_game = sorted(
        (m for m in entry.runtime_data.data.meetings if m.involves(opponent)),
        key=lambda m: m.start,
    )[1]
    freezer.move_to(return_game.start - timedelta(hours=1))
    entry.runtime_data.async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in cards() if c.get("title") == "Next match")
    text = Template(card["content"], hass).async_render(parse_result=False)
    assert "First round: win" in text and "22:18" in text
