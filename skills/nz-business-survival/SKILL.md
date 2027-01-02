---
name: nz-business-survival
description: "What share of new New Zealand businesses were still operating one to ten years later, from Stats NZ business demography. Use for 'how many businesses survive five years', 'what percentage of cafes, builders or shops started in 2021 are still going', business failure or survival rates by industry (19 broad industries), and by number of employees when they started. National percentages by start year and reference year. Not a forecast for one business, not insolvencies or liquidations, not regional, and not counts of businesses."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/new-zealand-business-demography-statistics-at-february-2026/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ business survival

Read the published survival rates of new enterprises from the yearly [Stats NZ business demography release](https://www.stats.govt.nz/information-releases/new-zealand-business-demography-statistics-at-february-2026/). The skill finds the newest release itself.

```bash
python3 skills/nz-business-survival/scripts/cli.py industry --name construction --started 2021 --json
python3 skills/nz-business-survival/scripts/cli.py industry --name "accommodation and food" --started 2021 --year 2026
python3 skills/nz-business-survival/scripts/cli.py industry --started 2021 --year 2026
python3 skills/nz-business-survival/scripts/cli.py size --employees 1-5 --started 2016
python3 skills/nz-business-survival/scripts/cli.py size --employees all --year 2026
python3 skills/nz-business-survival/scripts/cli.py groups
```

- `industry` and `size` give one row for each start year and later year. `--started` is the year of birth and `--year` the year looked at. Leave either out for all of them
- `years_after` is the gap between the two. For "after five years", take the rows where it is 5
- `--name` takes words from the 19 broad industry names, or `all` for all industries together. Cafes and restaurants are in "Accommodation & food services", builders and trades in "Construction", shops in "Retail trade"
- `groups` lists the industries, employee sizes and start years

## Read the results correctly

- `percent` is the share of enterprises born in the start year that existed at **every** February count since. One that stopped and restarted does not count as a survivor
- Years are counts at February, not calendar years
- A birth or a closure here is a change on the business register. An owner who sold, merged or restructured can count as closed. Do not read `100 - percent` as a failure or insolvency rate
- **All figures are provisional.** Stats NZ expects the largest changes in the latest years
- `size` is the employee group at birth as Stats NZ groups it. `0` means no paid employees, which is most new enterprises. Few enterprises start with 50 or more employees, so those rates move in large steps
- Start years differ in economic conditions. Do not join rates from different start years into one curve

## Limits

- National only. No region, no detailed industry (such as cafes alone) and no size within an industry
- Ten reference years and nine start years in each release
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes about 25 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for the workbook layout. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
