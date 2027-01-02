---
name: nz-visitor-arrivals
description: "How many overseas visitors arrived in New Zealand, from which countries and states, why they came and which airport they used, from Stats NZ's monthly border counts. Use for 'how many tourists came to NZ last month', 'visitors from Australia, China or the USA', 'NSW visitors landing at Queenstown Airport', 'holiday visitors in October', age, length of stay, and yearly totals since 2016. Monthly and year-ended figures by country, and by state or province for Australia, China, Japan, the UK, the US and Canada. Not migration or New Zealanders travelling overseas (use stats-nz), not visitor spending, hotel nights or flight times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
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
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/?dateFiltersID=379"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ visitor arrivals

Read the "International visitor arrivals to New Zealand" workbook from the monthly [Stats NZ international travel release](https://www.stats.govt.nz/information-releases/?dateFiltersID=379). The skill finds the newest release itself.

```bash
python3 skills/nz-visitor-arrivals/scripts/cli.py total --by month --json
python3 skills/nz-visitor-arrivals/scripts/cli.py total --by year
python3 skills/nz-visitor-arrivals/scripts/cli.py origins --name Australia
python3 skills/nz-visitor-arrivals/scripts/cli.py origins --within Australia --period year
python3 skills/nz-visitor-arrivals/scripts/cli.py profile --from "New South Wales" --detail port
python3 skills/nz-visitor-arrivals/scripts/cli.py profile --from NSW --detail purpose --name holiday --month 2025-08
python3 skills/nz-visitor-arrivals/scripts/cli.py profile --from China --period year --detail stay
```

- `total` gives all visitors: `--by month` for the last five years of months, `--by year` for year-ended totals back to 2016
- `origins` counts visitors by country (the top 30) and world region. `--within` gives the states or provinces of Australia, China, Japan, the United Kingdom, the United States or Canada
- `profile` describes visitors from one place, or from everywhere without `--from`. `--detail` is `purpose`, `age`, `stay`, `port`, `flight` (last overseas airport) or `citizenship`
- `--period month` is the default. `--period year` is the 12 months ended with that month
- `--month YYYY-MM` picks the month. Without it, the newest month is used with the same month of the four years before

## Read the results correctly

- **These are arrivals, not people.** Someone who visits twice is counted twice
- **Do not combine breakdowns.** The tables give NSW visitors on holiday and NSW visitors landing in Queenstown, but not NSW holidaymakers landing in Queenstown. No published figure answers that
- Say whether a figure is one month or a year ended. They sit in separate tables
- Visitors are overseas residents staying less than 12 months. `citizenship` includes New Zealand passport holders who live overseas
- State and province figures come from a sample of arrival cards, so small numbers are rough. Many people do not state one, shown as `Not stated`
- `port` is where the person cleared Customs. A port, airport or country with too few arrivals is left out of the table, so a missing name is not zero
- The "other" and "not stated" purposes are not shown, so purposes do not add to the total
- The median length of stay is in days. Every other figure is a count of arrivals
- 2020 to 2022 were affected by border closures

## Limits

- No daily figures, no visitor numbers for towns or regions, and no country outside the top 30 for that period
- An old `--month` is read from the newest edition with the same calendar month, which covers five years. Earlier years give an error
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes about 25 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for the tables. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
