---
name: nz-police-data
description: "Official New Zealand Police crime statistics by police district and year: recorded victimisations (assault, sexual offences, burglary, theft, robbery), proceedings against alleged offenders (including drug, traffic, fraud and weapons offences), and monthly Police demand and activity. Answers questions like 'how many burglaries in Waikato last year' or 'is assault rising in Northland'. National or one of 12 police districts, from 2018 (victimisations) or 2016 (proceedings). Also lists official Police Data NZ reports and definitions. Not for suburb, street or police-station figures, demographics, individual cases, court outcomes (use justice-data-nz) or crime prediction."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "New Zealand Police"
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
  thecolab.source_url: "https://www.police.govt.nz/about-us/publications-statistics/data-and-statistics/policedatanz"
  thecolab.allowed_domains: "www.police.govt.nz,police.govt.nz,public.tableau.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ Police Data

Aggregate Police statistics, read from the CSV export Police allow on their Tableau
workbooks. Every command supports `--json` and gives the source URL, retrieval time and
the date Police published the workbook.

## Commands

```bash
# one police district, every year
python3 scripts/cli.py area Northland --json
# split one year by offence
python3 scripts/cli.py area "Bay of Plenty" --year 2025 --breakdown --json
# national proceedings against alleged offenders
python3 scripts/cli.py area "New Zealand" --measure proceedings --json
# monthly Police demand (offences, non-offence demand and activity)
python3 scripts/cli.py area Canterbury --measure demand --year 2026 --json
# one offence over time, national or in a district
python3 scripts/cli.py trend --offence burglary --area Waikato --json
python3 scripts/cli.py trend --offence "drug offences" --measure proceedings --json
# find official reports, and the source's definitions
python3 scripts/cli.py victimisations --json
python3 scripts/cli.py proceedings --json
python3 scripts/cli.py datasets --json
python3 scripts/cli.py definitions --json
```

`--limit N` (1 to 100) keeps the newest rows and says how many it left out.
`demographics --measure VALUE` exits `7` (`unsupported_operation`): no tested export has those figures.

A statistics command takes 10 to 25 seconds, because the source asks for 10 seconds between requests.

## Reading the figures

- **Never add rows to a `Total` row.** Totals are Police's own and already include the rows beside them.
- `coverage` marks part years. 2018 is a part year for victimisations, and the current year is not finished. Do not compare either with a full year.
- `victimisations` covers offences with a victim (assault, sexual offences, harm or endanger persons, robbery, burglary, theft). For drug, traffic, fraud or weapons offences use `--measure proceedings`.
- Victimisations count crimes against people and places; proceedings count action against alleged offenders. One person can be counted more than once in both. A proceeding is not a conviction.
- `not_published` means Police list no figure for that offence and year. It is not a zero.
- Recorded crime is not a direct measure of all crime.
- `--area` needs the district's own name. Auckland is three districts (Auckland City, Waitemata and Counties/Manukau), so
  `Auckland` alone is refused with the names.
- Police districts are not council areas. Comparing districts needs their populations.
- Do not produce person-level, address-level, profiling or predictive-policing output.

## How the filter is checked

Tableau ignores a filter name it does not know and returns national figures. Only the police
district filter is sent, and an answer is returned only when its published total equals that
district's total in the unfiltered table. Otherwise the command exits `6`.

## Access and terms

- Tableau refuses some networks (exit `4`). It was tested from a New Zealand connection.
- Police set `allowDataAccess` on these workbooks. The command checks it every time and exits `7` if they turn it off.
- Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit New Zealand Police.

## Resources

- `scripts/cli.py` - commands; `scripts/police_statistics.py` - export reader and filter check
- `references/source-notes.md` - workbooks, filters and traps; `references/source-profile.json` - command schema
