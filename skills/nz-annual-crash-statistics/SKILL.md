---
name: nz-annual-crash-statistics
description: "Count New Zealand road crashes and people killed or hurt in past years, from the Ministry of Transport's Annual Crash Statement (1990 to 2024). Gives fatal, serious and minor crashes in each holiday period (Christmas, Easter, Matariki, King's Birthday, Labour Weekend), by weekday or weekend, and by road type, for the country, a region or a district, plus casualties by age, gender and travel mode. Use for the Easter road crashes in Waikato, or how many cyclists were injured. Not for this year's road toll, single crashes or locations, causes, or live traffic."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Ministry of Transport"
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
  thecolab.source_url: "https://figure.nz/table/WWP1J23wQ0YjyNX6"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand annual crash statistics

Road crashes and casualties by year, 1990 to 2024, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py holidays
python3 scripts/cli.py holidays --region Waikato --holiday Easter --year 2015-2024
python3 scripts/cli.py holidays --district all --holiday Christmas
python3 scripts/cli.py crashes --year 2015-2024
python3 scripts/cli.py crashes --district Hamilton --time-of-week all
python3 scripts/cli.py crashes --region all --road-type motorway
python3 scripts/cli.py casualties --mode cyclist --age 17
python3 scripts/cli.py casualties --mode all --json
```

- `holidays` covers `Christmas` (with New Year), `Easter`, `Matariki`, `King's Birthday` and `Labour Weekend`. All are shown by default.
- `crashes` covers whole years. `casualties` counts people and is **for New Zealand only**.
- `--year`: `latest` (default), `all`, `2019` or `2015-2024`.
- `--region` or `--district` takes a name or `all`. An unknown name returns an error listing the choices.
- The source crosses at most two of these at a time, for example district with holiday. Asking for more is an error.
- Every command takes `--json`.

## Reading the answer

- **Crashes are not people.** One fatal crash can kill several. For deaths use `casualties` (`killed`).
- **Don't add death-or-serious-injury to anything.** It is already fatal plus serious.
- **Christmas 2024 starts in December 2024** and runs into January 2025. Matariki starts in 2022.
- Christmas periods vary in length, so a bigger count can just mean more days.
- A `0` with a note means the source has no row, and its other rows add up to the national figure. If they don't, the answer is
  no value.
- National totals for whole years are added up from the published road-type or gender rows, and say so.
- People of unknown age are missing from every age table, so ages add to less than the total.
- The Auckland region and district differ by a few crashes in the source.
- The newest year is 2024. For the current road toll, use a source that covers this year.

## Source and terms

Ministry of Transport data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
