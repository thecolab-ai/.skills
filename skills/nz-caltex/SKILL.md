---
name: nz-caltex
description: "Look up Caltex truck stops and service stations in New Zealand by town, map area or facilities such as LPG vehicle filling, bottle swaps, AdBlue, trailer hire and car washes. Returns phone numbers, fuel types, weekly hours and closure notices. No prices or live availability."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Z Energy Limited (Caltex NZ)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.caltex.co.nz/find-a-station"
  thecolab.allowed_domains: "www.caltex.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Caltex New Zealand

Run from the skill folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --query Balclutha --service "LPG bottle fill" --service "Trailer hire"
python3 scripts/cli.py --kind truck-stop --service "AdBlue Diesel Exhaust Fluid" --json
python3 scripts/cli.py --bbox 171.23,-44.36,171.24,-44.35 --format geojson
```

Search [Caltex Find a station](https://www.caltex.co.nz/find-a-station)
by part of a name, address, suburb, city or region. Text ignores case
and accents. Either Manawatu-Wanganui or Manawatū-Whanganui finds both
region spellings. Wanganui or Whanganui alone searches town and site
details, excluding the region field. Partial names such as Wangan still match
the published regional spelling. A box takes west,south,east,north in WGS84 degrees.
Use `--kind service-station` or `--kind truck-stop` to distinguish sites
that share a name or address. Each repeated service must match an exact
listed label. AdBlue also matches AdBlue Diesel Exhaust Fluid.
Examples include LPG vehicle fill, LPG 9kg bottle swap,
Touchless car wash, Brush car wash, Workshop and Café. Unknown services
return the published labels and exit 2. Unmatched text also exits 2.
A valid map, kind or service selection without a text query can return
zero listings, including an empty GeoJSON feature collection.
An empty station directory exits 6.

Give the station type, full address, services, notices and edit date.
Include the listed `phone` and `listed_fuels` when relevant.
Only a true `pay_at_pump_247` indicates a published 24-hour payment option.
It gives no assurance of pump availability or shop hours.
Weekly hours use Pacific/Auckland time. Ambiguous values such as
`7.30:00am` have unknown meaning. Keep the literal text. A closure
notice takes precedence and weekly hours are withheld in that case.
No live operation, fuel prices, pump availability, holiday schedules
or guarantees for old entries. Unlisted facilities are unknown.

Include the locator URL and UTC retrieval time. Use `--json` or
`--format json` for records and `--format geojson` for points.
Totals count all locator entries before filtering. The newest edit is
directory-wide. Individual listings may be much older.
When `meta.skipped_count` is positive, report the partial coverage and
the names in `meta.skipped`. An empty selection on incomplete data exits 6.

[Caltex NZ](https://www.caltex.co.nz/about-caltex) operates under licence
through Z Energy. The site provides a [privacy policy](https://www.caltex.co.nz/privacy).
No open licence for the directory was identified. Do not assume permission
for redistribution or commercial use. See [source notes](references/source-notes.md).
