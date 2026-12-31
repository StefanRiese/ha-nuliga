<p align="center">
  <img src="branding/logo.svg" alt="nuLiga for Home Assistant" width="420">
</p>

# ha-nuliga

[![CI](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/ci.yml)
[![Validate](https://github.com/StefanRiese/ha-nuliga/actions/workflows/validate.yml/badge.svg)](https://github.com/StefanRiese/ha-nuliga/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/StefanRiese/ha-nuliga?sort=semver)](https://github.com/StefanRiese/ha-nuliga/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.3%2B-18bcf2.svg)](https://www.home-assistant.io)
[![Status: early release](https://img.shields.io/badge/status-early%20release-orange.svg)](CHANGELOG.md)
[![Sport: Handball](https://img.shields.io/badge/sport-handball-0f766e.svg)](docs/DATA_SOURCES.md)
[![Donate: PayPal](https://img.shields.io/badge/donate-PayPal-00457C?logo=paypal)](https://www.paypal.com/paypalme/stefanriese)
[![Open in the HA marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=StefanRiese&repository=ha-nuliga&category=integration)

Your team's next match, latest result and league table from [nuLiga](https://www.nuliga.de) in Home Assistant. No login and no account needed: the integration only reads public league pages and the team's official calendar feed.

First target is handball on the Hessian federation (HHV) portal, starting with **TuS Griesheim, male E-Jugend**. Other nuLiga federations and sports run the same software and should follow.

> **Early release.** Tested against Home Assistant 2026.10 and real nuLiga pages, but not yet by many users: please report problems in the [issues](https://github.com/StefanRiese/ha-nuliga/issues). Unofficial project, not affiliated with nuLiga.

## Features

- **Calendar** with every match of the team: teams, hall, address, match number. Cancelled matches are left out.
- **Next match** (start time) with opponent, home or away, hall and address as attributes.
- **Countdown** in minutes to the next match, and **Match today**, handy for match-day automations.
- **Last result**: win, draw or loss, with the league points (for example `2:0`) and, once the match report is online, the real score (`22:18`) and half-time score.
- **Form**: the last five results as `WWLDW`, with the current streak, plus a list of every match of the season with opponent and score for a dashboard.
- **Opponents**: every opponent with the first and second round of the season, as win, draw or loss with the goals, or still open. The sensor counts the matches left to play.
- **Previous meeting**: the next-match sensor shows how the first round against that opponent ended.
- **Table position** with the record, points, goals for and against, the gap to the leader and to the teams above and below, how many places the team gained or lost since the last matchday, and the **whole table** as an attribute for a dashboard card.
- **League overview**: a second calendar with every match of the league (other teams too) and a **League this week** sensor with all matches of the current match week, for example the results of your rivals.
- **Update intervals**: choose how often the portal is asked, and a shorter interval for match days (**Configure** on the integration). The shortest allowed interval is 10 minutes.
- **Match changes** as a Home Assistant event entity: pick it as a trigger in the automation editor, no YAML needed.
- **Change events**: `nuliga_match_changed` fires when a match is added, rescheduled or cancelled, when your team's result appears, or when your team's place or points in the table change. Changes are detected on each poll (every 120 minutes by default, see [update intervals](#update-intervals)).
- **Blueprints** for a match reminder, result messages, schedule-change alerts, table-change alerts, portal-problem alerts and a "time to leave" alert that uses the drive time to the hall, see [below](#blueprints).
- **New season**: when the season is over, a repair notice reminds you to use **Reconfigure** to point the team at its new league. Entities, dashboards and automations stay; the remembered goals and table trend start fresh in the new league.
- **Several teams**: add the integration once per team.

A match decided without playing (a team did not show up, or a ruling) counts like the table counts it, as 2:0 in league points, and is marked `walkover` on the last-result sensor. It has no match report, so it has no goals. A match of a withdrawn team is void and not counted.

If the calendar or the league pages cannot be read, the entities keep showing the last known data until the portal answers again; the *Portal problem* sensor tells you when that is the case. The last known data is not kept across a restart of Home Assistant (except goals and the table trend): until the first successful read after it, the result and table sensors are unavailable.

### Entities per team

| Entity | State | Attributes |
|---|---|---|
| `calendar.<team>_matches` | next match | all matches via the calendar |
| `sensor.<team>_next_match` | start time | `opponent`, `home`, `venue`, `address`, `match_number`, `league`, `end`, and if the teams have met before this season `previous_outcome`, `previous_score`, `previous_goals`, `previous_home`, `previous_date` |
| `sensor.<team>_countdown` | minutes (0 while running) | |
| `binary_sensor.<team>_match_today` | on from midnight of the match day until it ends | `start`, `opponent`, `home`, `venue` |
| `sensor.<team>_last_result` | `win`, `draw`, `loss` | `score` (points), `opponent`, `home`, `date`, `scored_points`, `conceded_points`, `walkover`, and when known `goals`, `half_time`, `goals_scored`, `goals_conceded` |
| `sensor.<team>_form` | last five results, oldest first, e.g. `WWLDW` | `results`, `wins`, `draws`, `losses`, `streak_type`, `streak_length` (these use the last five), `matches` (every played match, oldest first: `outcome`, `opponent`, `home`, `score`, `goals`, `walkover`, `date`) |
| `event.<team>_match_changes` | time of the last change | `event_type` (`added`, `rescheduled`, `cancelled`, `result`, `table`) and the data of the change |
| `sensor.<team>_table_position` | rank | `played`, `won`, `drawn`, `lost`, `points`, `teams`, `table` (every row), `points_to_leader`, `team_above`, `points_to_above`, `team_below`, `points_to_below`, `rank_history` (rank after each matchday seen), `rank_change` (places gained, negative if lost), and when all reports are known `goals_for`, `goals_against`, `goal_difference` |
| `calendar.<team>_league_matches` | next unplayed match of the league | every match of the league; played matches show their league points in the description |
| `button.<team>_refresh_now` | press to update | asks the portal right away instead of at the next interval (a diagnostic entity) |
| `binary_sensor.<team>_portal_problem` | on while a request to the portal fails | `failed` (`calendar`, `results`, `table` or `reports`), `reason` (`refused`, `unreachable` or `unreadable`), `next_attempt` (after a refusal). A diagnostic entity that stays available when the update fails. A single unreadable match report does not count |
| `sensor.<team>_opponents` | matches still to play | `opponents`: for each opponent in table order `opponent`, `rank`, and `first` and `second` (the round, `null` if not scheduled): `outcome` (`win`, `draw`, `loss`, `open`), `home`, `score` (goals if the report is online, else league points; `null` if open), `goals`, `walkover`, `date` |
| `sensor.<team>_league_this_week` | number of matches | `week_start`, `matches`: for each `home`, `away`, `start`, `ours`, `played`, `points`, `goals`, `rescheduled` |

### Diagnostics

For a bug report, open **Settings → Devices & services → nuLiga**, choose the three-dot menu of the team and **Download diagnostics**. The file has the counts of matches and table rows, the update interval and recent errors; the private calendar link is removed.

### Update intervals

Open **Settings → Devices & services → nuLiga**, choose **Configure** on the team. *Update interval* (default 120 minutes) is used on normal days and *Update interval on match days* (default 120 minutes) on a day with a match; set it lower so results show up sooner. The portal is a public service: the shortest interval is 10 minutes, and the shorter of the two values is used on a match day. Changing the values reloads the integration.

### When the portal refuses requests

nuLiga's portal sits behind bot protection that sometimes answers "Access Denied" (HTTP 403). The calendar usually keeps working, but the table, the results and the goals stop updating and stay at their last known values. The integration then leaves the league pages alone for an hour, doubling the wait after every further refusal up to a day, and shows a repair under **Settings → Repairs** with the time of the next attempt. If only the match reports are refused, only they are paused in the same way, and the table and the results keep updating. The repair disappears once the portal answers again. Every request names the integration and this project's page in its User-Agent, so the portal's operators can see who is asking. To be notified when this happens, use the *Portal problem* blueprint below.

### Event data

`nuliga_match_changed` carries `entry_id`, `change` (`added`, `rescheduled`, `cancelled`, `result` or `table`), `number`, `home`, `away`, `opponent` and `team_is_home`. Rescheduled matches add `start` and `previous_start`, results add `score`, `outcome` and, if the report is online, `goals` and `half_time`. A table change adds `rank`, `previous_rank`, `places` (positive if the team climbed, 0 if only the points changed), `points`, `previous_points`, `played` and `team_above`. Results of other teams in the league do not fire events, and neither do table changes that leave your team's place and points as they are. The event entity carries the same data. The blueprints use the bus event, which keeps working.

### Blueprints

| Blueprint | What it does | Import |
|---|---|---|
| Match reminder | Runs your action a set time before the next match | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Fmatch_reminder.yaml) |
| Result notification | Runs your action when a result appears, for example "Win 22:18 against TG Biblis" | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Fresult_notification.yaml) |
| Schedule change | Runs your action when a match is added, rescheduled or cancelled | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Fschedule_change_notification.yaml) |
| Table change | Runs your action when your team's place in the table changes, or its points: "Up to place 4 (from 5), 8:8 points" | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Ftable_change_notification.yaml) |
| Portal problem | Runs your action when requests to the portal fail, for example "nuLiga refuses requests for TuS Griesheim (results, table). Next attempt at 13:00.", and optionally when it works again. Can wait until the problem has lasted a while | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Fportal_problem_notification.yaml) |
| Time to leave | Asks Google Maps how long the drive to the hall takes and runs your action at the time you have to leave, for example "Leave at 08:50, the drive takes about 40 minutes". Needs the Google Maps Travel Time integration for its API key. Away matches only by default | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FStefanRiese%2Fha-nuliga%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fnuliga%2Fleave_for_match.yaml) |

Each blueprint lets you pick the action (for example a mobile notification) and gives it variables such as `text`, `opponent` and `home`; the blueprint's description lists them.

### Dashboard

[docs/dashboard.yaml](docs/dashboard.yaml) is a ready-made dashboard view with standard cards only: countdown, match today and table position tiles, the next match with the first-round result, form as coloured dots, the league table with your team in bold and the gaps to the teams around it, the opponents with the first and second round, this week's matches in the league, the calendar and a change log. The instructions are at the top of the file; the only thing to change is the entity prefix. It is tested against the real entities, so it stays in step with the integration.

## Where the data comes from

| Data | Source |
|---|---|
| Schedule, halls, addresses | Public team calendar feed (iCal) |
| Results, table | Public league page (HTML) |
| Real score, half-time | Result line of the public match report (HTML), once per match |

Details, URL patterns and quirks are in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

The real score comes from the match report. Only its result line is read: the report also lists referees, timekeepers and every scorer, and none of that is read or stored. Each played match is fetched once and the score is kept, so it needs no further requests, even after a restart.

## Installation

Requires Home Assistant 2026.3 or newer: that is the first version that shows icons shipped inside a custom integration.

[![Open in the HA marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=StefanRiese&repository=ha-nuliga&category=integration)

1. In the HA marketplace, search for **nuLiga** and download it, then restart Home Assistant. Until the integration is listed in the HA marketplace, use the button above, or open **Custom repositories**, add `https://github.com/StefanRiese/ha-nuliga` and choose **Integration**.
2. Go to **Settings → Devices & services → Add integration → nuLiga**.
3. Enter the portal of your federation (for example `hhv-handball.liga.nu`) and your club. Type a part of the club name, such as `Griesheim`, or the club number. If several clubs match, pick yours from the list.
4. Pick your team from the dropdown. It lists the teams of the club in this season's leagues, for example *männliche Jugend E – Männliche E-Jugend - Bezirksklasse-Süd*. The first team has no number in its name, the second one ends in *II*.

Only handball portals are supported for now.

## Roadmap

- [x] Data source research
- [x] Client: team calendar, schedule and results, standings (tested against real pages)
- [x] Polling coordinator (every 30 minutes) with change detection
- [x] Config flow: portal, club, team, and reconfigure for a new season
- [x] Calendar, sensors, countdown, match today and change events
- [x] Real score and goal difference from match reports
- [x] Blueprints: reminder, results, schedule changes, table changes, time to leave
- [x] German and English translations
- [x] CI with Home Assistant tests, hassfest and HA marketplace validation
- [x] First release (v0.1.0)
- [x] Options: update interval, shorter on match days
- [x] League overview: league calendar and this week's matches
- [x] Form, table trend and table-change events
- [x] Opponents with first and second round
- [x] Refresh button and diagnostics
- [ ] Tournament days
- [ ] Other sports and federations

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

Releases are described in the [changelog](CHANGELOG.md). Pushing a tag such as `v0.1.0` runs the release workflow: it checks the tag against `manifest.json`, runs the tests and publishes a GitHub release with that version's changelog section as notes (a version with a suffix such as `v0.2.0-beta.1` is marked as pre-release, which the HA marketplace hides). To print the notes for a version:

```
python scripts/release_notes.py 0.2.0
```

## Contributing

Issues and pull requests are welcome. Add an entry under **Unreleased** in the changelog for every user-visible change.

## Support

If the integration is useful to you, you can [buy me a coffee via PayPal](https://www.paypal.com/paypalme/stefanriese).

## License

[MIT](LICENSE)
