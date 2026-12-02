# ha-nuliga

Home Assistant integration for [nuLiga](https://www.nuliga.de) league data. First target: handball (HHV portal), starting with TuS Griesheim, male E-Jugend I.

> Early work in progress. Unofficial, not affiliated with nuLiga.

## Plan
- [x] Data source research: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)
- [x] Client: parse team iCal feed, schedule/results and standings (`custom_components/nuliga/client`, tested against real pages)
- [ ] Fetching + coordinator (30 min poll, honour `Cache-Control`)
- [ ] Config flow: portal, club, team
- [ ] Entities: calendar, next match, last result, table rank, change events
- [ ] DE/EN translations, HACS validation, CI

## Development
```
python -m venv .venv && .venv/bin/pip install icalendar beautifulsoup4 pytest
.venv/bin/python -m pytest
```
