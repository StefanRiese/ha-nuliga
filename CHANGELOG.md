# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

The section of a version is used as the release notes for that version. Write entries for people who use the integration, not for developers: say what changed for them. Use only these headings: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**, and optionally **Notes** for limits users should know about.

## [Unreleased]

### Added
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
- Not installable yet. There is no Home Assistant integration in this version, only the data client.
- Goals are not available because they exist only in match reports, which list referees by name.

[Unreleased]: https://github.com/StefanRiese/ha-nuliga/compare/HEAD
