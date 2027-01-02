---
name: nz-locky-docks
description: "Find Locky Dock secure bicycle parking in New Zealand by name, address, region or map box. Returns listed sites and coordinates where available. No live spaces, e-bike charging availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Big Street Bikers (Locky Dock)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.lockydock.co.nz/locations"
  thecolab.allowed_domains: "www.lockydock.co.nz,docs.google.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Locky Dock bicycle parking

Search the operator's national directory for a secure bike parking site.
Run from this directory. With no filters the CLI lists all published sites.
All queries accept `--json` or `--format json`.

```bash
python3 scripts/cli.py --search Kaiaua
python3 scripts/cli.py --region Whangarei --search library --json
python3 scripts/cli.py --bbox 174.74,-36.86,174.78,-36.84 --format geojson
```

- `--region` matches a full directory region from `meta.regions`.
  `--search` matches part of a name, region or address. Both ignore case
  and macrons. Combined filters must all match.
- `--bbox west,south,east,north` tests point containment locally including
  boundaries. Use WGS84 decimal degrees, longitude then latitude.
  `--format geojson` emits a FeatureCollection with provenance in `meta`.
  A missing coordinate gives null geometry. Such sites remain in non-box
  searches. They cannot be tested against a box.
- Quote the name, listed region and address, operator copyright, source URL
  and UTC retrieval time. The directory has no published update date.
  It cannot confirm current operation, available spaces, charging, prices
  or bookings.
- Report `returned` out of `total` listings. If `partial`, name and count
  `skipped` rows, `missing_addresses` and `missing_points`. Missing points
  cover matching text and region **before** the map filter. Missing addresses
  include sites that might match a text search on the missing address. A box result
  with missing points may be incomplete. No match applies only to the
  published text. A lone name without the expected column headings could
  be a site or a region. It is skipped and subsequent sites have unknown
  region until the next confirmed heading.

## Reuse

© Big Street Bikers. The [operator terms and privacy policy](https://cdn.prod.website-files.com/643f4877b0b60a39186c6b34/6a41b20fefbf7671c2981e20_Terms%20and%20Conditions%20June%202026.pdf)
cover the parking service. No express directory licence or permission for
commercial reuse found. [Google terms](https://policies.google.com/terms?hl=en-NZ)
prohibit automated access contrary to machine-readable instructions.
The public spreadsheet path is allowed by [robots.txt](https://docs.google.com/robots.txt).
Space requests to this host by at least one second.

See [source notes](references/source-notes.md).

A verified header-only CSV exits 0. An unknown region in a complete listing
exits 2. A miss that could be due to skipped rows, a lost region heading
or missing search data exits 6.
