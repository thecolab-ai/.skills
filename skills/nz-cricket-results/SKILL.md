---
name: nz-cricket-results
description: "Look up New Zealand cricket results by year, team and gender for the Black Caps, White Ferns and Super Smash. Returns match dates, venues, winners, margins and tie details from Cricsheet. Partial historical records, no live scores or fixtures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cricsheet"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://cricsheet.org/downloads/"
  thecolab.allowed_domains: "cricsheet.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ cricket results

Run from the skill folder. Select `international` for the Black Caps or
White Ferns, or `smash` for domestic Super Smash. Choose `male` or `female`
as in the [Cricsheet match downloads](https://cricsheet.org/downloads/).
Use the **start year** in venue-local calendar dates. Seasons can span years.
An optional `--team` matches a substring of either team name, ignoring case.

```bash
python3 scripts/cli.py international male 2019 --team England --json
python3 scripts/cli.py international female 2026 --team Bangladesh
python3 scripts/cli.py smash male 2026 --team Canterbury --json
```

- Report the date, format and teams with the full `outcome`. Keep `method`
  and all units in `by`, including innings plus runs. A tie may include a
  separate `eliminator` or `bowl_out`. A draw and no result are distinct.
- Cite Cricsheet, the archive URL, UTC retrieval time and `latest_data`
  (most recent indexed start date across that archive). Preserve the warning
  even for recent matches. This is a partial historical record with no
  guaranteed update interval. See [missing matches](https://cricsheet.org/missing/).
  Cricsheet also withholds matches involving Afghanistan men.
- A single ZIP contains the available matches for that selection. Report the
  number matched and archive count. Missing records cannot establish that a
  match was never played. No scores, forecasts, team sheets or fixtures.

[Cricsheet licensing](https://cricsheet.org/licensing/) places the JSON data
under the [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).
Credit Cricsheet, state the licence and keep its notices when reusing the data.
The fixture is a trimmed extract from Cricsheet match 1539525 under that licence.

See `references/source-notes.md` for limitations. `scripts/provenance.py`
supplies the JSON envelope. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` includes one live archive.
