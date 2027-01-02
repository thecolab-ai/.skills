---
name: nt-environment-licences
description: "Search Northern Territory, Australia environmental licence maps by licence number, licensee, activity, mapped status or location. Returns EPA environment protection sites and waste discharge points, including historical records. No verification of legal standing or current discharge."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.nt.gov.au/dataset/environment-protection-licenced-sites"
  thecolab.allowed_domains: "data.nt.gov.au,ftp-dlrm.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT environmental licences

Read the Northern Territory Government's [environment protection sites](https://data.nt.gov.au/dataset/environment-protection-licenced-sites)
or [waste discharge locations](https://data.nt.gov.au/dataset/waste-discharge-site-locations-for-environment-protection-licences-and-waste-discharge-licences)
with Python 3.10+ and internet access. Space requests at least ten seconds apart.

```bash
python3 scripts/cli.py sites --licence EPL215 --json
python3 scripts/cli.py discharges --status Proposed --json
python3 scripts/cli.py discharges --bbox 130.93,-12.53,130.94,-12.52 --format geojson
```

- Select a layer. `sites` contains indicative site points. `discharges` includes discharge points associated with either licence type. Report the layer and licence number as printed, including bare numbers or placeholders. One licence can have several records. `laiskey` retains the source parcel key with internal spaces and placeholders, or null if absent or unreadable. Keys may repeat. Report object IDs in `meta.unreadable_laiskey` for damaged keys. The other fields remain available.
- Combine a `--licensee` substring with exact `--licence`, `--activity` (discharge type on the second layer) and `--status` labels, ignoring case. A space or dash between EPL, EPA or WDL and the number is optional. On discharges, Abattoir also finds the source spelling Abbatoir when only that spelling is listed. Omit filters to browse. Use --json for consistent JSON. An empty export is unverifiable and exits 6. Follow `meta.next_page` using `--page` from 1, up to 25 matches per page, until null.
- `--bbox` uses inclusive west,south,east,north in WGS84 decimal degrees. GeoJSON returns a FeatureCollection. These points are approximate. They do not delineate parcels or impact zones. A missing or suspect coordinate yields null geometry and is excluded from box searches. Check layer-wide `partial`, `unmapped` and `skipped` even on filtered results.
- Quote the source URL, attribution, DBF export date and UTC retrieval time. Individual record dates are unknown. Mapped status can include historical or proposed records. This is not a determination of valid authority, current activity or compliance. Document URLs are unverified source links, null if absent or unusable.
- Exit 2 means invalid input or a verified filter miss on a populated layer, 4 blocked, 5 unavailable and 6 changed or unverifiable data. The file server can close connections even when the catalogue works. Do not report this as no matches.

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Supplied by the Department of Lands, Planning and Environment. Copyright Northern Territory Government. Identify filtering and conversion when reusing results. See [source notes](references/source-notes.md).

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
