---
name: au-nandos
description: "Find Nando's restaurants in Australia by state and branch name and check a branch's street address and posted local opening hours. Personal non-commercial use only. No live open status, date-specific holiday confirmation or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Nando's Australia"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.nandos.com.au/restaurants"
  thecolab.allowed_domains: "www.nandos.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nando's Australia

From the skill folder, search the public restaurant links by state code
and part of the branch identifier. Both filters are optional. Spaces and
hyphens match interchangeably. The brand prefix is optional. For full names
you can also use "Canning Vale" for `canningvale` or "155 Clarence St" for
`clarence-st-155`. Street ranges such as "79–85 Bourke St" work too.
Copy the full branch identifier to hours.

```bash
python3 scripts/cli.py list --state WA --match tuart --json
python3 scripts/cli.py hours wa/tuart-hill --json
python3 scripts/cli.py hours vic/dandenong-plaza-shopping-centre
```

- List covers one sitemap. It searches URL names only. A suburb may appear
  only in a street address. Absence from the list cannot establish closure.
  The sitemap modification date describes the link, not the hours.
- Report the branch address, weekday labels and separate public holiday
  entry exactly as posted, in restaurant local time (24-hour clock).
  Street addresses decode HTML entities. NT postcodes published as three
  digits starting with 8 are displayed with a leading zero.
  No effective dates are shown. A weekday closure may be temporary.
  Never infer hours on a specific date, open now, or service availability.
- Hours also returns the listed telephone number, which can be shared by
  multiple branches, and ticked facilities such as Wheelchair Access.
  Null fields and omitted amenities are unknown.
- Include the source URL, UTC retrieval time and copyright. Total counts
  distinct branch identifiers and unreadable entries before filtering or one
  detail page. Repeated identifiers count once and are withheld. Report
  `partial`, `skipped_count` and `skipped` for duplicate or malformed entries
  and missing, invalid or future sitemap dates. A miss in an incomplete
  sitemap cannot rule out a matching branch. Missing matches,
  incomplete schedules and blocked requests return errors.

© Copyright Nando's 2026. The [terms of service](https://www.nandos.com.au/terms-of-service)
section 11 restricts use to personal, non-commercial purposes. Retain
copyright notices. Do not copy, redistribute or commercially reuse material
without permission. See [source notes](references/source-notes.md).

A sitemap without verifiable branches exits 6. No match with skipped entries also exits 6.
