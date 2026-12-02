# ha-nuliga

[![CI](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/StefanRiese/ha-nuliga?include_prereleases&sort=semver)](https://github.com/StefanRiese/ha-nuliga/releases)
[![Release workflow](https://github.com/StefanRiese/ha-nuliga/actions/workflows/release.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![HACS: Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.1%2B-18bcf2.svg)](https://www.home-assistant.io)
[![Status: pre-release](https://img.shields.io/badge/status-pre--release-orange.svg)](CHANGELOG.md)
[![Sport: Handball](https://img.shields.io/badge/sport-handball-0f766e.svg)](docs/DATA_SOURCES.md)

Your team's next match, latest result and league table from [nuLiga](https://www.nuliga.de) in Home Assistant. No login and no account needed: the integration only reads public league pages and the team's official calendar feed.

First target is handball on the Hessian federation (HHV) portal, starting with **TuS Griesheim, male E-Jugend**. Other nuLiga federations and sports run the same software and should follow.

> **Pre-release.** The data client works and is tested against real pages. The Home Assistant integration itself is not usable yet, see the [roadmap](#roadmap). Unofficial project, not affiliated with nuLiga.

## Planned features

- **Calendar** with every match of the team: teams, hall, address, match number.
- **Next match** and **countdown** sensors, including home or away.
- **Last result** with a win, draw or loss state (league points, for example `2:0`).
- **Table position** with played games, record and points.
- **Change events** when a match is added, rescheduled or cancelled.
- **Several teams** in one installation, one entry per team.

## Where the data comes from

| Data | Source |
|---|---|
| Schedule, halls, addresses | Public team calendar feed (iCal) |
| Results, table | Public league page (HTML) |

Details, URL patterns and quirks are in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md). Match reports are deliberately not read, because they list referees and timekeepers by name.

## Installation

Not installable yet. Once released, the plan is:

1. In HACS, open **Custom repositories**, add this repository and choose **Integration**.
2. Download **nuLiga** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → nuLiga**.

## Roadmap

- [x] Data source research
- [x] Client: team calendar, schedule and results, standings (tested against real pages)
- [ ] Fetching and a polling coordinator (30 minutes, honouring cache headers)
- [ ] Config flow: portal, club, team
- [ ] Calendar, sensors and change events
- [ ] German and English translations
- [ ] CI with hassfest and HACS validation, first release

## Development

```
python -m venv .venv
.venv/bin/pip install icalendar beautifulsoup4 pytest
.venv/bin/python -m pytest
```

The client in `custom_components/nuliga/client` has no Home Assistant imports and is tested with real, trimmed public pages in `tests/fixtures`. Fixtures must not contain personal data.

Releases are described in the [changelog](CHANGELOG.md). Pushing a tag such as `v0.1.0` runs the release workflow: it checks the tag against `manifest.json`, runs the tests and publishes a GitHub release with that version's changelog section as notes (pre-release for `0.x`). To print the notes for a version:

```
python scripts/release_notes.py 0.1.0
```

## Contributing

Issues and pull requests are welcome. Add an entry under **Unreleased** in the changelog for every user-visible change.

## License

[MIT](LICENSE)
