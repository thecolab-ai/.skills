---
name: nz-work-injury-rates
description: "Work-related injury claims per 1,000 full-time workers in New Zealand by year, from Stats NZ using ACC claims. Use for 'how dangerous is construction or farming compared with other industries', 'workplace injury rate in Canterbury', 'are work injuries going down', rates by industry, region, age, sex or self-employed, claim numbers by occupation and injury type, and national fatal and serious (entitlement) claims. Calendar years 2002 onwards. Not ACC costs or financial-year claim counts (use acc-injury-claims-nz), not sport or road injuries, not named employers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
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
  thecolab.source_url: "https://www.stats.govt.nz/topics/injuries/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ work injury rates

Read the yearly [Stats NZ work-related injury claims release](https://www.stats.govt.nz/information-releases/?dateFiltersID=63). The skill finds the newest release itself.

```bash
python3 skills/nz-work-injury-rates/scripts/cli.py rates --by industry --name construction --json
python3 skills/nz-work-injury-rates/scripts/cli.py rates --by industry --year 2025
python3 skills/nz-work-injury-rates/scripts/cli.py rates --by region --name wellington --from 2016
python3 skills/nz-work-injury-rates/scripts/cli.py claims --by occupation --year 2024
python3 skills/nz-work-injury-rates/scripts/cli.py claims --by injury --name burns
python3 skills/nz-work-injury-rates/scripts/cli.py summary --from 2020
```

- `rates` gives claims per 1,000 full-time equivalent workers (FTEs) by `industry`, `region`, `sex`, `age`, `employment` or `total`
- `claims` gives numbers of claims in **thousands**, by the same groups and by `occupation` and `injury`
- `summary` gives national figures: claims, people claiming, claims with entitlement payments, and fatal claims
- Years: the last five by default. Use `--year` for one, or `--from` for that year onwards
- `--name` takes words from a group's name. Leave it out for every group

## Read the results correctly

- **The newest year is provisional.** `provisional` is true for it, and late claims can still raise it
- **Do not compare rates before 2016 with later ones** without saying so. The survey behind the worker numbers changed in 2016. A warning appears when an answer crosses that line
- A rate is claims, not people and not severity. Claims are those ACC accepted, so injuries never claimed are missing
- `value` null with `marker` `..` means not available. Industry figures for 2002 to 2008 are withdrawn by Stats NZ
- Claims are rounded to the nearest hundred. `0` thousand means fewer than 50, not none
- Each year is the calendar year of the injury. ACC's own figures use years to June and will not match
- Regions are where the injury happened. Some are joined, such as Gisborne/Hawke's Bay
- Fatal claims are **not** a full count of deaths at work. They take up to two years to settle, so the last two years are low, and they are randomly rounded to base 3
- Small industries such as mining move a lot from year to year

## Limits

- National tables only: no industry within a region, no employer names and no rate by occupation (Stats NZ does not publish one)
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes about 25 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ, using ACC data

See `references/source-notes.md` for the tables. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
