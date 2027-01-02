---
name: nz-irrigated-land
description: "How many hectares of New Zealand farmland are irrigated, by region and by irrigation system (flood, spray, micro), from Stats NZ farm surveys. Use for 'how much irrigated land is in Canterbury, Otago or Hawke's Bay', 'is irrigation growing', 'how much dairy land is irrigated', and history for 2002, 2017 and 2022 by region, farm type, land use or system such as centre pivots. Regional totals only. Not irrigation bans or water restrictions (use nz-irrigation-restrictions), not water take consents (use nz-water-takes), not individual farms or schemes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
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
  thecolab.source_url: "https://www.stats.govt.nz/indicators/irrigated-land-data-to-2022/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ irrigated land

Read irrigated hectares from two Stats NZ sources: the yearly [agricultural production statistics](https://www.stats.govt.nz/information-releases/?dateFiltersID=4) and the [irrigated land indicator](https://www.stats.govt.nz/indicators/irrigated-land-data-to-2022/). The skill finds the newest edition of each.

```bash
python3 skills/nz-irrigated-land/scripts/cli.py region --name Canterbury --json
python3 skills/nz-irrigated-land/scripts/cli.py region --system total
python3 skills/nz-irrigated-land/scripts/cli.py region --name "Hawkes Bay" --system micro
python3 skills/nz-irrigated-land/scripts/cli.py region --name "New Zealand" --year 2024
python3 skills/nz-irrigated-land/scripts/cli.py history --by region --name Otago
python3 skills/nz-irrigated-land/scripts/cli.py history --by farm-type --name dairy
python3 skills/nz-irrigated-land/scripts/cli.py history --by system --year 2022
```

- `region` gives the newest figures (2022 and 2024) for each region, island and New Zealand, by system: `total`, `flood`, `spray` or `micro`
- `history` gives 2002, 2017 and 2022 by `region` or `farm-type`, and 2017 and 2022 by `land-use` or `system`. Its systems split spray into centre pivots and travelling lines

## Read the results correctly

- **`S` is suppressed, not zero.** Several regions have no 2024 figure, Waikato and Southland totals among them. `hectares` is null and `marker` says why
- `-` is what Stats NZ prints for "nil or zero". The systems do not always add to the total, so do not subtract to fill a gap
- 2022 was a census of farms and 2024 a sample survey. Small changes between them can be sampling error
- `published_change_percent` is Stats NZ's own figure from unrounded numbers. Do not work out others from rounded hectares
- `region` is rounded to the nearest 100 hectares and `history` is not. Both describe the same 2022 census
- `farm-type` is the main activity of the whole farm, and `land-use` is what the irrigated land itself is used for. The dairy figures differ for that reason
- The figures are land that **was** irrigated in the year to 30 June, on farms registered for GST. 2007 and 2012 asked a different question, so Stats NZ leaves them out

## Limits

- No district, catchment, scheme or farm figures, and no water volumes
- Not every yearly release has an irrigation table. The June 2025 release has none. `newer_releases_without_irrigation` names those passed over
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes 20 to 60 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for tables. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
