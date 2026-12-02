"""Parse the per-team iCal feed (`getTeamMeetingsWebcal`)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from icalendar import Calendar

from .models import Meeting

TZ = ZoneInfo("Europe/Berlin")
MAX_ICS_BYTES = 1_000_000


def _description_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


def _as_local(value) -> datetime:
    if not isinstance(value, datetime):
        return datetime.combine(value, datetime.min.time(), tzinfo=TZ)
    return value.replace(tzinfo=TZ) if value.tzinfo is None else value.astimezone(TZ)


def parse_team_calendar(raw: bytes) -> list[Meeting]:
    if len(raw) > MAX_ICS_BYTES:
        raise ValueError("calendar feed too large")
    if not raw.rstrip().upper().endswith(b"END:VCALENDAR"):
        raise ValueError("incomplete calendar response")
    meetings = []
    for item in Calendar.from_ical(raw).walk("VEVENT"):
        start = _as_local(item.decoded("DTSTART"))
        end = (
            _as_local(item.decoded("DTEND"))
            if item.get("DTEND") is not None
            else start + timedelta(hours=1)
        )
        info = _description_fields(str(item.get("DESCRIPTION", "")))
        number = info.get("Begegnungs-Nr")
        summary = str(item.get("SUMMARY", ""))
        home, away = info.get("Heim", ""), info.get("Gast", "")
        if not (home and away):
            # Fallback: "<league> <home> vs <away> (<nr>)"
            match = re.search(r"\s(.+) vs (.+?)(?: \(\d+\))?$", summary)
            home, away = (match.group(1), match.group(2)) if match else ("", "")
        meetings.append(
            Meeting(
                uid=str(item.get("UID", "")),
                number=int(number) if number and number.isdigit() else None,
                league=str(item.get("DESCRIPTION", "")).split("\n", 1)[0].strip(),
                home=home,
                away=away,
                start=start,
                end=end,
                venue=info.get("Halle", ""),
                address=info.get("Adresse", ""),
                cancelled=str(item.get("STATUS", "")).upper() == "CANCELLED",
            )
        )
    return sorted(meetings, key=lambda m: m.start)
