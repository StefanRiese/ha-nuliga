import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from release_notes import release_notes  # noqa: E402

SAMPLE = """# Changelog

## [Unreleased]

### Added
- Next thing.

## [0.2.0] - 2027-01-10

### Fixed
- A bug.

## [0.1.0] - 2026-12-20

### Added
- First release.

[Unreleased]: https://example.invalid/compare/v0.2.0...HEAD
[0.1.0]: https://example.invalid/releases/tag/v0.1.0
"""


def test_middle_section():
    notes = release_notes(SAMPLE, "0.2.0")
    assert notes == "### Fixed\n- A bug.\n"


def test_last_section_drops_link_definitions():
    notes = release_notes(SAMPLE, "v0.1.0")
    assert "First release" in notes and "example.invalid" not in notes


def test_unknown_version_exits():
    with pytest.raises(SystemExit):
        release_notes(SAMPLE, "9.9.9")


def test_real_changelog_has_unreleased():
    assert release_notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), "Unreleased")
