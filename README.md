<p align="center">
  <img src="custom_components/nuliga/brand/logo.svg" alt="nuLiga for Home Assistant" width="420">
</p>

# ha-nuliga

[![CI](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml)
[![Validate](https://github.com/StefanRiese/ha-nuliga/actions/workflows/validate.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/StefanRiese/ha-nuliga?include_prereleases&sort=semver)](https://github.com/StefanRiese/ha-nuliga/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![HACS: Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.1%2B-18bcf2.svg)](https://www.home-assistant.io)
[![Status: pre-release](https://img.shields.io/badge/status-pre--release-orange.svg)](CHANGELOG.md)
[![Sport: Handball](https://img.shields.io/badge/sport-handball-0f766e.svg)](docs/DATA_SOURCES.md)

Your team's next match, latest result and league table from [nuLiga](https://www.nuliga.de) in Home Assistant. No login and no account needed: the integration only reads public league pages and the team's official calendar feed.

First target is handball on the Hessian federation (HHV) portal, starting with **TuS Griesheim, male E-Jugend**. Other nuLiga federations and sports run the same software and should follow.

> **Pre-release.** The data client works and is tested against real pages. The integration works and is tested against Home Assistant 2026.2, but has not had a release yet, see the [roadmap](#roadmap). Unofficial project, not affiliated with nuLiga.

## Features

- **Calendar** with every match of the team: teams, hall, address, match number. Cancelled matches are left out.
- **Next match** sensor (start time) with opponent, home or away, hall, address and match number as attributes.
- **Last result** sensor: win, draw or loss, with the score in league points (for example `2:0`) and opponent.
- **Table position** sensor with played games, record, points and the number of teams.
- **Change events**: `nuliga_match_changed` is fired when a match is added, rescheduled or cancelled, or when a new result appears. Changes are detected on each poll, every 30 minutes.
- **Several teams**: add the integration once per team.

If the league pages cannot be read, the calendar and next match keep working and only the result and table sensors become unavailable.

### Entities per team

| Entity | State | Attributes |
|---|---|---|
| `calendar.<team>_matches` | next match | all matches via the calendar |
| `sensor.<team>_next_match` | start time | `opponent`, `home`, `venue`, `address`, `match_number`, `league`, `end` |
| `sensor.<team>_last_result` | `win`, `draw`, `loss` | `score`, `opponent`, `home`, `date`, `scored_points`, `conceded_points` |
| `sensor.<team>_table_position` | rank | `played`, `won`, `drawn`, `lost`, `points`, `teams` |

### Event data

`nuliga_match_changed` carries `entry_id`, `change` (`added`, `rescheduled`, `cancelled` or `result`), `number`, `home`, `away`, plus `start` and `previous_start` for rescheduled matches or `score` for results.

## Where the data comes from

| Data | Source |
|---|---|
| Schedule, halls, addresses | Public team calendar feed (iCal) |
| Results, table | Public league page (HTML) |

Details, URL patterns and quirks are in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md). Match reports are deliberately not read, because they list referees and timekeepers by name.

## Installation

There is no release yet, so install the current version from the repository:

1. In HACS, open **Custom repositories**, add `https://github.com/StefanRiese/ha-nuliga` and choose **Integration**.
2. Download **nuLiga** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → nuLiga**.
4. Enter the portal of your federation (for example `hhv-handball.liga.nu`) and your club number. The club number is the `club=` value in the address of your club's page on the portal. Then pick your team.

Only handball portals are supported for now.

## Roadmap

- [x] Data source research
- [x] Client: team calendar, schedule and results, standings (tested against real pages)
- [x] Polling coordinator (every 30 minutes) with change detection
- [x] Config flow: portal, club, team
- [x] Calendar, sensors and change events
- [x] German and English translations
- [x] CI with Home Assistant tests, hassfest and HACS validation
- [ ] First release
- [ ] Options: poll interval, include or skip tournament days
- [ ] Other sports and federations
- [ ] Countdown sensor

## Development

```
# client only, no Home Assistant needed
python -m venv .venv
.venv/bin/pip install icalendar beautifulsoup4 pytest
.venv/bin/python -m pytest

# integration tests, Python 3.13 or newer
pip install pytest-homeassistant-custom-component icalendar beautifulsoup4
python -m pytest tests_ha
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
