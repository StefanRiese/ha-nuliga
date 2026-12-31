# nuLiga data sources (handball, HHV portal)

Verified 2026-12-02 against `hhv-handball.liga.nu`. All of this is public and needs no login.

| Source | URL pattern | Gives | Used for |
|---|---|---|---|
| Team iCal feed | `/cgi-bin/WebObjects/nuLigaHBDE.woa/wa/getTeamMeetingsWebcal?teamid=<id>&token=<t>` | All matches of one team: time, teams, hall, address, match no., status. `Cache-Control: max-age=900`. | Calendar, next match |
| League page | `.../groupPage?championship=<c>&group=<g>` | Standings table + current schedule | Table position |
| Full schedule | `.../groupPage?displayTyp=vorrunde&displayDetail=meetings&championship=<c>&group=<g>` | Every match of the group with league points (e.g. `2:0`) | Results |
| Match report | `.../groupMeetingReport?meeting=<m>&championship=<c>&group=<g>` (linked from the result cell of the full schedule) | Final and half-time score in goals; also referees, timekeepers and scorers, which are never read | Real score, goal difference |
| Team page | `.../teamPortrait?teamtable=<tt>&championship=<c>&group=<g>` | Contains the "Kalender herunterladen" link (iCal URL with `teamid` and `token`) | Discovering the iCal URL |
| Club search | `.../clubSearch?federation=<F>&federations=<F>&searchFor=<name>` (the federation code, e.g. `HHV`, is read from the portal's front page) | Clubs whose name contains the text, with the club id in the link and the federation number in brackets. The result also lists contact persons; those are never read. | Finding the club in the setup flow |
| Club page | `.../clubTeams?club=<id>` | All teams of a club with their group IDs | Setup flow |

Notes:
- The iCal `token` is shown on the public team page, so it is not a secret, but it is still kept out of logs.
- The iCal feed has **no results**. Results come from the schedule HTML.
- The full schedule is not always under `displayTyp=vorrunde`. For a main round that follows a qualification round (seen 2026-12-30 on `bhv-handball.liga.nu`, championship `AV 2026/27`, group 495968) that page has no table, and its "Spielplan (Gesamt)" link points to `displayTyp=rueckrunde`, which has all matches. The integration asks for `vorrunde` first, follows that link when the table is missing, and remembers the view until Home Assistant restarts or the integration is reloaded.
- Leagues that publish goals (seen 2026-12-30 on `bhv-handball.liga.nu`, group 495968) have `Tore` and `+/-` columns before `Punkte` in the standings, and goals instead of league points in the schedule. The points column is found by its header. The rest of these notes describes leagues without goals.
- Schedule results are *league points*. Goals (e.g. `22:18`) exist only in the match report (`groupMeetingReport`). The report also lists referee and timekeeper names and every scorer, so the integration reads only its result line. Each played match's report is fetched once and the score is stored.
- A match without a score has a code in the result cell instead. `NH` and `NG`: home or guest team did not show up (the other team wins 2:0). `WH` and `WG`: ruling against the home or guest team (the other team wins 2:0). `ZH` and `ZG`: home or guest team withdrawn (void). These are the codes seen across several leagues; the table counts the first four as played. Walkovers have no match report.
- Date and weekday cells are blank for the 2nd+ match of a day. A time followed by `v` means the match was rescheduled (verlegt).
- No bot protection was hit on these public pages on 2026-12-02. By 2026-12-15 the portal's CDN (Akamai) answered `groupPage` with `403 Access Denied` for the integration's requests, while the iCal feed still worked. The integration sends `User-Agent: ha-nuliga/<version> (+https://github.com/StefanRiese/ha-nuliga)`, reads at most 3 match reports per update, polls no more often than every 10 minutes, and after a 403 leaves the league pages and reports alone for 1 hour, doubling up to 24 hours. If only the match reports are refused, only they wait. A repair issue tells the user while that lasts.
- Other federations run the same software on their own `*.liga.nu` portals; the URL path segment (`nuLigaHBDE`) differs per sport.

## The first team
TuS Griesheim (club 69708, HHV, region Darmstadt), season 2026/27:

| Team | nuLiga name | Group | Teamtable |
|---|---|---|---|
| E-Jugend I | männliche Jugend E, Bezirksklasse-Süd | 492433 | 2237065 |
| E-Jugend II | männliche Jugend E II, 2. Bezirksklasse-Süd | 492349 | not looked up |

nuLiga calls the first team just "männliche Jugend E"; "I" is not part of its name.
