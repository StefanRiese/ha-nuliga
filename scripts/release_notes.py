"""Print the changelog section of one version, for use as release notes.

Usage: python scripts/release_notes.py <version|Unreleased> [changelog-path]
"""

import re
import sys
from pathlib import Path


def release_notes(text: str, version: str) -> str:
    wanted = version.lstrip("v")
    heading = re.compile(r"^## \[([^\]]+)\](?:\s*-\s*(\S+))?\s*$", re.M)
    matches = list(heading.finditer(text))
    for index, match in enumerate(matches):
        if match.group(1).lstrip("v").lower() == wanted.lower():
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            body = text[match.end() : end]
            # Drop reference-style link definitions such as "[0.1.0]: https://..."
            body = re.sub(r"^\[[^\]]+\]:\s+\S+\s*$", "", body, flags=re.M)
            return body.strip() + "\n"
    raise SystemExit(f"version {version!r} not found in changelog")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    path = Path(sys.argv[2] if len(sys.argv) == 3 else Path(__file__).parent.parent / "CHANGELOG.md")
    sys.stdout.write(release_notes(path.read_text(encoding="utf-8"), sys.argv[1]))
