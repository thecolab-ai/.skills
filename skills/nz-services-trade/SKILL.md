---
name: nz-services-trade
description: "New Zealand's exports and imports of services by type of service and partner country, each quarter from June 2014, from Stats NZ. Use for 'how much software or computer services do we export to Australia', 'what does New Zealand spend on overseas insurance, royalties, consulting or advertising', tourism, travel and international education export earnings by country, and top markets for a service. NZ dollars, with confidential amounts marked. Not goods such as dairy, meat or cars (use nz-overseas-trade), not visitor numbers (use nz-visitor-arrivals), not company names."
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
  thecolab.source_url: "https://www.stats.govt.nz/large-datasets/csv-files-for-download/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ services trade

Read the services rows of the quarterly [Stats NZ International trade](https://www.stats.govt.nz/information-releases/?dateFiltersID=3528) download. The skill finds the newest quarter itself.

```bash
python3 skills/nz-services-trade/scripts/cli.py trade --service "computer services" --country Australia --flow exports --json
python3 skills/nz-services-trade/scripts/cli.py trade --service "computer services" --country US --country AU --quarters 8
python3 skills/nz-services-trade/scripts/cli.py trade --service "education related travel" --flow exports --country all --limit 10
python3 skills/nz-services-trade/scripts/cli.py trade --service total --country total --quarter 2026Q3
python3 skills/nz-services-trade/scripts/cli.py trade --country Fiji --service all --flow imports
python3 skills/nz-services-trade/scripts/cli.py services --match software
python3 skills/nz-services-trade/scripts/cli.py countries --match korea
```

- `trade` needs `--service` and `--country`. Each takes a name, a code, `total` (the published total) or `all` (every one). Repeat either for several
- The default is the newest quarter. Use `--quarter 2026Q3`, or `--quarters N` for the last N
- Rows run from the newest quarter back, then by flow, then largest value first. `--country all` with one service therefore gives its top markets. The default limit is 50 rows
- `services` lists the 79 services with their parent. `countries` lists partner codes

## Read the results correctly

- `value_nzd` is NZ dollars for **one quarter**, not a year and not a month. Values are not adjusted for season or inflation
- **`confidential` means a value exists and Stats NZ withheld it.** `value_nzd` is then null. Over half of all rows are like this. Never read it as zero, and never say a top-markets list is complete when `confidential_rows` is above 0
- For up to 60 service and country pairs, `no_rows_for` lists absent rows if no records were skipped. That is not a zero either
- **Services overlap.** "Computer services" includes "Computer software". Do not add a service to its `parent`, or all countries to the total
- Travel is what visitors spend here (exports) or New Zealanders spend abroad (imports). International students' spending is "Education related travel", while "Education services" is teaching sold across the border. Air fares are under transport
- "Travel" and "Transportation" are separate from goods freight in `nz-overseas-trade`
- `flag` is `revised` when Stats NZ changed an earlier figure

## Limits

- The download is about 20 MB (150 MB unpacked), so a first answer takes 30 to 60 seconds. It is kept for up to one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`). Later answers take a few seconds
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests
- A new quarter comes out about nine weeks after it ends
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for files and columns. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
