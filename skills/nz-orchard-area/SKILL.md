---
name: nz-orchard-area
description: "How many hectares of apples, kiwifruit, avocados, wine grapes and other fruit, nuts, vegetables and flowers are grown in each New Zealand district and region, from the Stats NZ farm census. Use for 'how much kiwifruit is grown in Western Bay of Plenty', 'which district grows the most apples', 'what crops are grown in Hastings', 'area of vineyards in Marlborough', green against gold kiwifruit, and greenhouse crops. District figures are for June 2022, with June 2024 for main crops by region. Not harvest tonnes, yields, prices, exports or named orchards."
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
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/?dateFiltersID=4"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ orchard and crop area

Read crop areas from the Stats NZ [agricultural production statistics](https://www.stats.govt.nz/information-releases/?dateFiltersID=4). The skill finds the newest farm census with district tables, and the newest yearly survey with crop tables.

```bash
python3 skills/nz-orchard-area/scripts/cli.py census --crop apples --place Hastings --json
python3 skills/nz-orchard-area/scripts/cli.py census --crop kiwifruit --place "Western Bay of Plenty"
python3 skills/nz-orchard-area/scripts/cli.py census --crop avocados --level region
python3 skills/nz-orchard-area/scripts/cli.py census --crop "wine grapes" --level district --limit 10
python3 skills/nz-orchard-area/scripts/cli.py census --place "Hawkes Bay" --group vegetables
python3 skills/nz-orchard-area/scripts/cli.py recent --crop kiwifruit
python3 skills/nz-orchard-area/scripts/cli.py recent --region Marlborough
```

- `census` gives June 2022 areas for about 70 crops in 67 districts and 17 regions. Give a crop, a place or both
- `--crop` takes words from the crop's name. Without it, `--group` picks `fruit` (default, with nuts, olives and hops), `vegetables`, `flowers` (with nursery crops) or `indoor`
- With a crop and no `--place`, places come largest first. `--level` is `district` (default) or `region`
- A place name such as Gisborne or Wellington can be both a district and a region. Both are returned and labelled
- `recent` compares 2022 with 2024 by region, for the main crops only: apples, avocados, kiwifruit, wine grapes, blackcurrants, cherries, onions, potatoes, squash, peas and sweet corn

## Read the results correctly

- **District figures are from June 2022, before Cyclone Gabrielle.** The cyclone damaged orchards in Hawke's Bay and Tairāwhiti in early 2023. Say the date, and give `recent` for those regions too
- **`S` is suppressed, not zero.** `area` is null and `marker` says why. A suppressed district can be larger than the ones listed, so check `suppressed_places` before naming the largest
- Kiwifruit is canopy area, other fruit is planted area, and vegetables are harvested area. They are not the same thing, so do not add them
- `indoor` crops are in **square metres**, not hectares. 10,000 square metres is one hectare
- Total kiwifruit is a row of its own. Do not add it to green, gold and other
- Stats NZ adds small random changes to the census figures to protect farms, so small areas are rough
- 2022 was a census of farms and 2024 a sample survey, rounded to 10 hectares. Some of the change between them is sampling error
- `-` in `recent` is what Stats NZ prints for "nil or zero"

## Limits

- Farms registered for GST only. Home gardens are not counted
- No district figures since 2022. The next farm census is for June 2027. `newer_releases_without_crops` names later releases with no crop table
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so a first answer takes 25 to 50 seconds. Answers are kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for the tables. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
