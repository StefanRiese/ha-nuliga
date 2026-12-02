# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

The section of a version is used as the release notes for that version. Write entries for people who use the integration, not for developers: say what changed for them. Use only these headings: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**, and optionally **Notes** for limits users should know about.

## [Unreleased]

### Added
- Club search by name in the setup: type a part of the club name instead of looking up the club number. If several clubs match, you choose from a list. The club number still works.
- Season rollover: a **Reconfigure** option points a team at its new league without losing entities or history, and a repair notice appears when the season is over (no upcoming match and the last one more than three weeks ago).
- Real score and half-time score on the last-result sensor, and goals for, goals against and goal difference on the table sensor. They come from the result line of the match report only; referee, timekeeper and scorer data is never read. Each match is read once, a few per refresh, and stored so a restart needs no new requests.
- Three automation blueprints: match reminder, result notification and schedule change notification.
- Countdown sensor (minutes to the next match) and a "Match today" binary sensor, both updated every minute without new requests.
- The table sensor now carries the whole league table as an attribute.
- Change events now include `opponent` and `team_is_home`, and result events include `outcome`, `goals` and `half_time` when known.
- Home Assistant integration: calendar of all matches, next match, last result and table position per team.
- Setup in the UI: enter the portal and club number, then pick the team. German and English translations.
- `nuliga_match_changed` event when a match is added, rescheduled or cancelled, or a result appears.
- The calendar keeps working when the league pages cannot be read; only the result and table sensors become unavailable.
- Tests against Home Assistant, plus hassfest and HACS validation in CI.
- Logo and icon (light and dark) for Home Assistant, shipped in the integration's `brand` folder.
- GitHub Actions: tests on every push and pull request, and a release workflow that publishes the changelog section as release notes.
- Data client for nuLiga handball portals, without any Home Assistant dependency.
- Parser for the team calendar feed (iCal): matches with teams, hall, address, match number and cancellation status.
- Parser for the league schedule page: results as league points, matches carried over from earlier dates, and rescheduled matches.
- Parser for the standings table.
- Tests using real, trimmed public pages from the HHV portal.
- Documentation of the public data sources and their quirks in `docs/DATA_SOURCES.md`.
- First supported team: TuS Griesheim, male E-Jugend (Bezirksklasse-Süd, season 2026/27).

### Notes
- Handball portals only. Install through a HACS custom repository until the first release.
- Goals appear shortly after a result, once the match report is online. If it is not there yet, the next poll picks it up.

[Unreleased]: https://github.com/StefanRiese/ha-nuliga/compare/HEAD
