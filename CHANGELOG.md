# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

The section of a version is used as the release notes for that version. Write entries for people who use the integration, not for developers: say what changed for them. Use only these headings: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**, and optionally **Notes** for limits users should know about.

## [Unreleased]

## [0.9.3] - 2026-12-31

### Changed
- When nuLiga refuses only the match reports, only they are paused, and longer after every refusal, up to a day. The table and the results keep updating, and the repair says that just the goals are missing. Before, the wait never grew beyond an hour.

### Fixed
- A cancelled match that takes place after all is announced again, as an added match. A match that is already cancelled when it first appears is no longer announced as added.
- Matches of a withdrawn team no longer show up in the league calendar and in **League this week**.
- **Reconfigure** to another team in the same league no longer keeps the table trend of the old team.
- A page or calendar with unexpected content no longer makes all entities unavailable: they keep the last known data, and the **Portal problem** sensor turns on.
- Deleting a team also deletes its stored goals and table trend.

## [0.9.2] - 2026-12-30

### Fixed
- **Points in leagues that count goals**: the table showed the goals (113:104) as league points (6:2) when nuLiga lists goals in the table. The points, the gaps to the other teams and the table notifications were wrong there. The league calendar no longer calls the goals of such a league "League points".
- Results that were played long ago are no longer announced as new when the portal did not answer at the start of Home Assistant and does later.
- **Match today** keeps showing today's match after it is over, instead of the details of the next one.
- **Goals**: match reports that cannot be read no longer keep older ones from being read.
- **Match reminder** blueprint: reminds you again when a match is rescheduled or cancelled within the reminder time and the next one is within it too. Import the blueprint again to get this.
- **Time to leave** blueprint: no second message after the time to leave when details of the match change or the sensor is unavailable for a moment. Import the blueprint again to get this.

## [0.9.1] - 2026-12-30

### Fixed
- **Results of main-round groups**: for a group that follows a qualification round ("Hauptrunde"), results, form and last result were unavailable and the **Portal problem** sensor stayed on, because nuLiga keeps the schedule of such a group on a different page. The integration now finds it there. Thanks to @2012Jakob for the report and the analysis.

## [0.9.0] - 2026-12-22

### Changed
- **Old data instead of "unavailable"**: when nuLiga cannot be read, the entities keep showing the last known matches, results and table until it answers again. The **Portal problem** sensor still turns on, and now lists every part that failed. After a restart of Home Assistant there is no old data until the first successful read.

### Fixed
- Results that were already known are no longer announced again as new when the portal answers after a failure. Changes made in the meantime are announced once.

## [0.8.1] - 2026-12-17

### Changed
- **Default update interval is now 120 minutes**, on normal days and on match days (before 30 and 10 minutes), so the portal refuses requests less often. Intervals you set under **Configure** stay as they are; to get results sooner on match days, set a shorter match-day interval there.

### Fixed
- **Bavaria and other portals that write the season short**: the setup dialog found the club but no teams on portals such as `bhv-handball.liga.nu`, which write the season as "2026/27" instead of "2026/2027". Thanks to @Catcher-in-the-corn for the report and the fix.

## [0.8.0] - 2026-12-15

### Added
- **Portal problem** sensor: on while a request to nuLiga fails, with what failed (calendar, results, table or reports) and why (refused, unreachable or unreadable), and after a refusal the time of the next attempt. It stays available when the update fails. A diagnostic entity, so it is hidden from the default dashboard.
- **Portal problem notification** blueprint: runs your action when requests to the portal fail, for example a message to your phone, and optionally again when it works again. It can wait until the problem has lasted a while, so a single failed update does not wake you.

### Fixed
- The text of the "nuLiga refuses requests" repair passes Home Assistant's validation again.

## [0.7.0] - 2026-12-15

### Added
- **Repair when nuLiga refuses requests**: if the portal answers the league pages with "Access Denied", a repair under **Settings → Repairs** says so and names the time of the next attempt. Before, the table and the results just went unavailable without a word. The repair disappears once the portal answers again.

### Changed
- **Gentler on the portal**: after a refusal the integration leaves the league pages and match reports alone for an hour, and twice as long after every further refusal, up to a day. The calendar is still read at every update.
- **Fewer requests**: at most 3 match reports are read per update instead of 8, so filling in the goals of a season takes a few more updates.
- **Shortest update interval is now 10 minutes** instead of 5. A shorter interval set before is treated as 10 minutes.
- Requests now name the integration's version and project page, so the portal's operators can see who is asking.

## [0.6.1] - 2026-12-11

### Fixed
- **Smoother Home Assistant**: reading the nuLiga pages and the match calendar now runs in the background, at every update and in the setup dialog. Before, it could hold up Home Assistant for a moment on small hardware such as a Raspberry Pi.

## [0.6.0] - 2026-12-07

### Added
- **Opponents** sensor: every opponent in table order with the first and second round of the season, each as win, draw or loss with the goals, or still open. The state is the number of matches left to play. The dashboard example has a matching table.

## [0.5.0] - 2026-12-03

### Added
- **Refresh now** button: updates the data right away instead of waiting for the next interval, for example just after a match. It is a diagnostic entity, so it is hidden from the default dashboard.
- **Download diagnostics** on the integration: matches, table rows, update interval and recent errors for a bug report. The private calendar link is removed.

### Fixed
- **New season**: when you use **Reconfigure** to move a team to a new league, the remembered goals and the table trend of the old league are dropped. Before, the old league's ranks could show up in the trend of the new one.

## [0.4.0] - 2026-12-02

### Added
- **Table changed**: when your team's place in the table or its points change, the integration fires a new change of the type `table`. It is the event type "Table changed" of the **Match changes** entity (pick it as a trigger in the automation editor, no YAML needed) and a `nuliga_match_changed` event with `rank`, `previous_rank`, `places`, `points`, `previous_points`, `played` and `team_above`. Other teams' results that do not move your team are ignored.
- **Table change** blueprint: runs your action with a ready-made sentence such as "Up to place 4 (from 5), 8:8 points", on a change of place or of place and points.

## [0.3.1] - 2026-12-02

### Added
- **Time to leave** blueprint: shortly before an away match it asks Google Maps how long the drive to the hall takes and runs your action at the time you have to leave, for example a phone notification "Leave at 08:50 for the match against TG Eberstadt II, the drive takes about 40 minutes". It follows a rescheduled match and falls back to a fixed drive time if Google Maps does not answer. It needs the Google Maps Travel Time integration for its API key.

## [0.3.0] - 2026-12-02

### Added
- **Update intervals** can be set under **Configure** on the integration: one for normal days and a shorter one for match days, so results appear sooner. The shortest interval is 5 minutes, the defaults are 30 and 10 minutes.
- A **League matches** calendar with every match of the league, including the other teams. Played matches show their league points in the description.
- A **League this week** sensor with all matches of the current match week (Monday to Sunday), for example to see how your rivals did. Its `matches` attribute is meant for a dashboard card.
- The table position sensor shows the gap in points to the leader and to the teams above and below, how many places the team gained or lost since the last matchday (`rank_change`), and the rank after every matchday seen (`rank_history`). The history starts with this version, it cannot be reconstructed for earlier matchdays.
- The dashboard example shows the new data.

### Notes
- On match days the portal is asked more often than before (every 10 minutes instead of 30). Set both intervals to 30 to keep the old behaviour.

## [0.2.3] - 2026-12-02

### Fixed
- Removed two duplicate icon files that the newest Home Assistant validation (hassfest) rejects. The icon looks the same: Home Assistant uses the normal icon for dark mode too.

## [0.2.2] - 2026-12-02

### Changed
- HACS now knows the integration is meant for Germany, Austria and Switzerland, the countries where nuLiga is used.
- The README lists the new `matches` attribute of the Form sensor and explains the installation through HACS.

## [0.2.1] - 2026-12-02

### Added
- The **Form** sensor lists every played match of the season (`matches`) with opponent, home or away, and the score in goals (in league points if no match report is online yet), so a dashboard can show them one by one. The `WWLDW` state, the record and the streak still use the last five matches.

## [0.2.0] - 2026-12-02

### Added
- **Form** sensor: the last five results as `WWLDW`, with wins, draws, losses and the current streak.
- The next-match sensor shows how the first round against that opponent ended (`previous_outcome`, `previous_score`, `previous_goals`, `previous_home`, `previous_date`).
- **Match changes** event entity (added, rescheduled, cancelled, result). It appears as a trigger in the automation editor.
- A ready-made dashboard example in `docs/dashboard.yaml`, tested against the real entities.
- High-resolution (`@2x`) versions of the logo and the dark icon and logo.

### Changed
- Requires Home Assistant 2026.3 or newer, the first version that shows icons shipped inside a custom integration. Tests now run against the latest Home Assistant, including a check that the icon and logo are served.

### Fixed
- A match decided without playing (a team did not show up, or a ruling) was shown as not played, so it was missing from the last result, the form and the change events. It now counts as 2:0 like in the table, and the last-result sensor shows `walkover`. Matches of withdrawn teams stay void.
- Goal totals are no longer blocked by a walkover, which has no match report.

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

[Unreleased]: https://github.com/StefanRiese/ha-nuliga/compare/v0.9.0...HEAD
[0.9.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/StefanRiese/ha-nuliga/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/StefanRiese/ha-nuliga/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/StefanRiese/ha-nuliga/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.2.3...v0.3.0
[0.2.3]: https://github.com/StefanRiese/ha-nuliga/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/StefanRiese/ha-nuliga/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/StefanRiese/ha-nuliga/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/StefanRiese/ha-nuliga/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/StefanRiese/ha-nuliga/releases/tag/v0.1.0
