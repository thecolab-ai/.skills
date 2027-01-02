---
name: nz-airport-service-disclosures
description: "How Auckland, Wellington and Christchurch airports performed each year since 2011: passenger survey scores out of 5 (security and check-in waiting, toilets, comfort, cleanliness, finding your way), breakdowns and hours lost for runways, airbridges, baggage systems and departures delayed by the airport, and the average airport charge per passenger. Taken from the airports' yearly disclosures to the Commerce Commission. Use for 'which airport do passengers rate best', 'how often do Auckland Airport's airbridges or bag belts break down', 'how much does the airport charge airlines per passenger'. Not for live flights or delays today, minutes spent in a queue, parking, airfares, or other airports such as Queenstown."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington,canterbury"
  thecolab.category: "transport"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/airports/regulated-airports-performance-and-data/information-disclosed-by-airports/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ airport service and charges

Passenger survey scores, equipment interruptions and average charges that Auckland, Christchurch
and Wellington airports disclose to the Commerce Commission each year. No key. Standard library only.

```bash
python3 skills/nz-airport-service-disclosures/scripts/cli.py satisfaction --question security --terminal domestic
python3 skills/nz-airport-service-disclosures/scripts/cli.py satisfaction --airport Wellington --question "average survey" --all-years
python3 skills/nz-airport-service-disclosures/scripts/cli.py interruptions --service airbridges --json
python3 skills/nz-airport-service-disclosures/scripts/cli.py interruptions --airport Auckland --service baggage --causes
python3 skills/nz-airport-service-disclosures/scripts/cli.py charges --per passenger
python3 skills/nz-airport-service-disclosures/scripts/cli.py charges --airport Christchurch --year 2020 --json
```

Without `--year` or `--all-years`, each airport's newest year is given.

## Reading the answer

- **Years differ.** Auckland and Christchurch report years to 30 June, Wellington to 31 March. Each row has
  `period_start` and `period_end`. The file is updated about a year after the year ends, so say which year it is.
- **Scores are ratings** from 1 (poor) to 5 (excellent) by passengers about to board. "Security inspection waiting
  time 4.1" is satisfaction with the wait, not minutes. The question "Average survey score" is the overall figure.
- Quarters are those of the reporting year: quarter 1 is July to September at Auckland and Christchurch, and April to
  June at Wellington.
- **Blank is not zero.** The airports wrote 0 where there was no survey, mostly in 2020 to 2022. The skill
  returns null and `meta.questions_without_scores` counts questions with nothing at all.
- **An interruption** is 15 minutes or longer without a service that a scheduled flight needed. Planned work and
  runway closures for weather are not counted. `--causes` splits them between the airport, airlines or others, and
  undetermined.
- "On-time departure delay" counts flights held up more than 15 minutes mainly by such interruptions. It is
  not a punctuality rate.
- **Charges** are averages the airport received, mostly from airlines. They are not a fee on a ticket. The combined
  "airfield and terminal" rows already include the others.
- `meta.warnings` marks a published average that is wrong because it counts a missing quarter as 0.

## Limits

- Only these three airports are regulated this way. Others, such as Queenstown, are refused with the list.
- Busy-hour capacity, profits, assets and building plans are in the same file but not returned.
- Not for flights today (use `nz-airports`), parking, airfares, or security and border levies.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission.

Exit codes: 2 unknown airport, question or year, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
