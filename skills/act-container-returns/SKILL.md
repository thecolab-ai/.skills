---
name: act-container-returns
description: "Find ACT Container Deposit Scheme return points for bottles and cans in Canberra, Australia. Read listed opening hours, holiday exceptions, donation or refund options and service notices by location. Does not verify current availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Exchange for Change"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://actcds.org.au/return-points/"
  thecolab.allowed_domains: "actcds.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT container returns

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --search "cash-back"
python3 scripts/cli.py --point mitchell --json
python3 scripts/cli.py --point anu-donation-station
python3 scripts/cli.py --search "drop and go" --bbox 149,-35.5,149.2,-35.1 --format geojson
```

With no filters, read the [ACT scheme directory](https://actcds.org.au/return-points/).
Search matches part of a name, map address or return point type, ignoring
case, accents, quotes and dash styles. “Drop and Go”, “cashback” and “RVM”
match the scheme's point types. Report returned and total listings, any skipped entries and the
source URL with UTC retrieval time. The directory has no revision date.

Map coordinates come from the directory markers. Use `--bbox minLon,minLat,maxLon,maxLat`
for local point containment including boundaries in WGS84. Use `--format geojson`
for a FeatureCollection with longitude first. Spatial requests skip unlocated points.
Report any `coordinate_issues`. A malformed coordinate leaves verified addresses,
hours and notices available for ordinary lookups.

For hours, notices or refund choices, use the listed slug with `--point`.
Read notices first, including breakdowns, account requirements and
donation restrictions. Preserve the regular schedule and special days
as printed in Canberra local time (Australia/Sydney, AEST or AEDT).
A listed point may be unavailable even during its regular hours.

Cite the individual link and page revision if present. Flag unknown
dates and revisions over one year old. Notices can be old and have no
separate timestamps. Missing features leave refund methods unknown.
Do not infer a cash refund, container eligibility or live opening status.

[Exchange for Change terms](https://actcds.org.au/terms-conditions/)
disclaim accuracy and currency. No open licence was identified. Check
permission for reuse. See [source notes](references/source-notes.md).
