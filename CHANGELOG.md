# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

The section of a version is used as the release notes for that version. Write entries for people who use the integration, not for developers: say what changed for them. Use only these headings: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**, and optionally **Notes** for limits users should know about.

## [Unreleased]

### Changed
- Requires Home Assistant 2026.3 or newer, the first version that shows icons shipped inside a custom integration. Tests now run against the latest Home Assistant, including a check that the icon and logo are served.

### Added
- High-resolution (`@2x`) versions of the logo and the dark icon and logo.

## [0.1.0] - 2026-12-02

First release. Handball portals only; tested with the Hessian handball federation (HHV).

### Added
- Home Assistant integration for nuLiga league data, set up in the UI: enter the portal and your club, then pick the team. Type part of the club name, or enter the club number. German and English.
- Calendar with every match of the team, and a **Next match** sensor with opponent, home or away, hall and address.
- **Countdown** (minutes to the next match) and **Match today**, updated every minute without new requests.
- **Last result** (win, draw or loss) with the league points. Once the match report is online, it also shows the real score and half-time score.
- **Table position** with the record, points, goals for, goals against and goal difference, and the whole league table as an attribute for a dashboard card.
- `nuliga_match_changed` event when a match is added, rescheduled or cancelled, or when your team's result appears. It includes opponent, home or away and, for results, the outcome and score.
- Three automation blueprints: match reminder, result notification and schedule change notification.
- **Reconfigure** to point a team at its new league when the season changes, keeping entities and history, and a repair notice when the season is over.
- Logo and icon, light and dark.

### Notes
- Only the result line of a match report is read, never referees, timekeepers or scorers. Each match is read once and the score is stored, so a restart needs no new requests.
- Goals appear shortly after a result, once the match report is online. If it is not there yet, the next poll (every 30 minutes) picks it up.
- If the league pages cannot be read, the calendar, next match and countdown keep working; only the result and table sensors become unavailable.
- Other sports and federations, and options for the poll interval, are planned.

[Unreleased]: https://github.com/StefanRiese/ha-nuliga/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/StefanRiese/ha-nuliga/releases/tag/v0.1.0
