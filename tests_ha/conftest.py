import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / "tests" / "fixtures"
HOST = "hhv-handball.liga.nu"
NOW = "2026-12-02 12:00:00+01:00"  # fixtures hold the 2026/27 season; keep tests deterministic


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations, freezer):
    freezer.move_to(NOW)
    yield


@pytest.fixture
def portal(aioclient_mock):
    """Serve the real, trimmed public pages instead of the network."""

    def text(name):
        return (FIX / name).read_text(encoding="utf-8")

    base = rf"https://{re.escape(HOST)}/cgi-bin/WebObjects/nuLigaHBDE\.woa/wa/"
    aioclient_mock.get(f"https://{HOST}/", text=text("portal_root.html"))
    for term, page in (("Griesheim", "one"), ("TG", "many"), ("zzzzqq", "none")):
        aioclient_mock.get(
            re.compile(base + rf"clubSearch\?.*searchFor={term}$"),
            text=text(f"club_search_{page}.html"),
        )
    aioclient_mock.get(re.compile(base + r"clubTeams\?"), text=text("club_teams.html"))
    aioclient_mock.get(re.compile(base + r"teamPortrait\?"), text=text("team_portrait.html"))
    aioclient_mock.get(
        re.compile(base + r"getTeamMeetingsWebcal\?"),
        content=(FIX / "team_meetings.ics").read_bytes(),
    )
    aioclient_mock.get(
        re.compile(base + r"groupMeetingReport\?"), text=text("report_result.html")
    )
    aioclient_mock.get(
        re.compile(base + r"groupPage\?.*displayDetail=meetings"), text=text("group_meetings.html")
    )
    aioclient_mock.get(re.compile(base + r"groupPage\?"), text=text("group_page.html"))
    return aioclient_mock


def report_calls(mock) -> int:
    return sum("groupMeetingReport" in str(call[1]) for call in mock.mock_calls)
