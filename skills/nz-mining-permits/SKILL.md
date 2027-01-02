---
name: nz-mining-permits
description: "Find current New Zealand mining, exploration, prospecting, oil and gas permits and the applications being considered: what for (gold, coal, ironsand, gas), where, status, area, granted and expiry dates. Search by region, near a place, by mineral, name or permit number, or list permits that expire soon. Also lists public gold fossicking areas and mineral land recently relinquished. From New Zealand Petroleum & Minerals (NZP&M). Use for \"are there gold mining permits near Waihī\", \"what exploration is proposed in Taranaki\", \"when does permit 41808 expire\". Does not cover permit holders' names, expired or declined permits, resource consents, production volumes or wells."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "New Zealand Petroleum & Minerals, Ministry of Business, Innovation and Employment"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps"
  thecolab.allowed_domains: "gis.nzpam.govt.nz,www.nzpam.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ mining, oil and gas permits

The current permit register for minerals and petroleum, plus applications for new permits.

## Commands

```bash
python3 skills/nz-mining-permits/scripts/cli.py permits --region taranaki --commodity petroleum
python3 skills/nz-mining-permits/scripts/cli.py permits --near -37.39,175.84 --km 5
python3 skills/nz-mining-permits/scripts/cli.py permits --region otago --expires-by 2027-06-30 --json
python3 skills/nz-mining-permits/scripts/cli.py permits --type fossicking
python3 skills/nz-mining-permits/scripts/cli.py applications --region "west coast" --mineral gold --limit 10
python3 skills/nz-mining-permits/scripts/cli.py lookup 41808 --format geojson
python3 skills/nz-mining-permits/scripts/cli.py relinquished
```

- Filters for `permits` and `applications`: `--commodity`, `--region`, `--mineral`, `--type`, `--status`, `--name`, `--since` (status
  date), and `--expires-by` for permits. They combine.
- Place: `--near LAT,LON` with `--km` (1 to 200, default 5), or `--bbox minLon,minLat,maxLon,maxLat`. Both return every permit that
  **touches** the area, however large the permit is. You supply coordinates; place names are not looked up.
- `lookup NUMBER` finds a permit or application, and anything that follows on from that permit.
- 25 records come back at a time. `meta.total` is the full count and `meta.next_offset` gives the next `--offset`.
- `--format geojson` adds outlines.

## Answering

- **Keep permits and applications apart.** An application has not been granted.
- **A passed expiry date does not mean the permit has ended.** Permits marked "Extension Pending" or "Subsequent Permit Pending"
  stay listed while a decision is made. Give both the date and the status.
- Do not say a status began on its status date. Some dates are years older than the status they sit beside.
- `partial` with "could not be checked" names permits missing the detail you filtered on. Mention them.
- `broad_permits` lists permits for a whole group of minerals. They may include the one asked about, so mention them too.
- "Taranaki" finds minerals in Taranaki Region and petroleum in Taranaki Basin, which reaches offshore.
- Say when the data was retrieved and that it may now be out of date. NZP&M's terms ask for this.
- Do not say whether someone may enter, mine or fossick on land.

## Not covered

- Permit holders and operators. Many are private people, so the skill never asks for those fields. The
  [NZP&M webmaps](https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps) show them.
- Expired, surrendered and declined permits, and applications to change or extend a permit.
- Wells and exploration reports: use `nz-petroleum-wells`. Daily gas production: use `nz-gas-market`.
- `relinquished` shows the latest decision round only, for minerals only.

## Terms

Crown copyright. NZP&M material may be [reproduced with attribution if accurate and not misleading](https://www.nzpam.govt.nz/about/copyright),
except where others hold rights. Its [webmap page](https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps) asks users to state
when data was acquired and that it may be out of date.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — layers, fields, traps and terms
