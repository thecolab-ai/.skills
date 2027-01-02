---
name: nz-tourism-data
description: "Look up how full New Zealand hotels, motels, holiday parks and backpackers were, by month and area: occupancy rate, guest nights (domestic and international), guest arrivals and length of stay since June 2020, from MBIE's Accommodation Data Programme. Use for \"how full were Queenstown hotels in October\", \"guest nights in Rotorua\" or \"are more international visitors staying in Auckland\". Does not cover visitor spending, visitor numbers outside commercial accommodation, Airbnb and holiday homes, room prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://teic.mbie.govt.nz/teiccategories/datareleases/adp/"
  thecolab.allowed_domains: "teic.mbie.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ tourism data

Monthly commercial accommodation figures for the country, 31 tourism regions, regional councils and council districts.

## Commands

```bash
python3 skills/nz-tourism-data/scripts/cli.py accommodation Queenstown --property hotels --from 2026-10
python3 skills/nz-tourism-data/scripts/cli.py accommodation "New Zealand" --json
python3 skills/nz-tourism-data/scripts/cli.py accommodation Rotorua --from 2025-01 --to 2025-12 --json
python3 skills/nz-tourism-data/scripts/cli.py areas
```

- With no dates, `accommodation` shows the last 13 months, so the newest month sits beside the same month a year earlier.
- `--property`: `total`, `hotels`, `motels-large`, `motels-small`, `backpackers`, `holiday-parks`, `lodges`. The split is
  published for tourism regions only.
- Each run downloads about 38 MB of data, compressed in transit.

## Answering

- **Name the month and the kind of area.** "Rotorua" is both a tourism region and a council district, and the boundaries
  can differ.
- **Compare the same month in different years.** Tourism is strongly seasonal.
- **`withheld` and `no data` are not zero.** Small areas are often withheld to protect businesses.
- Quote `data_quality` when it is Medium or Low. The figures are survey estimates.
- `occupancy_rate_percent` is for places that were open. `capacity_utilisation_percent` also counts units that were closed.
- Pass on anything in `meta.warnings`, such as an old file or a notice that the series is paused.

## Not covered

- **Visitor spending.** MBIE paused its regional spending estimates in October 2026 over concerns with the method.
- **Visitor counts.** The reuse terms for MBIE's visitor volumes series are not confirmed.
- Figures before June 2020: Stats NZ's earlier survey used a different method and is not comparable.

## Terms

CC BY 4.0, credit MBIE and the Accommodation Data Programme. The data site links to
[MBIE's copyright page](https://www.mbie.govt.nz/copyright), which could not be opened directly from our networks; see
`references/source-notes.md` for how the licence was confirmed. The data site has no robots.txt.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — licence check, file layout and traps
