---
name: melbourne-building-permits
description: "Search the City of Melbourne building permit register in Victoria, Australia by street address, issue date, permit number or council reference. Returns work descriptions, estimated costs and certificate labels. Excludes planning applications."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/building-permits/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Building Permits

Find building permit and certificate records. The City covers Melbourne Certification
Group works inside and outside the municipality, plus private building surveyor
works in the municipality. Coverage does not extend to all of Greater Melbourne.

```bash
python3 scripts/cli.py --address 'Queen Victoria Market' --since 2026-01-01 --until 2026-12-01 --limit 2 --json
python3 scripts/cli.py --council-ref BP-2019-1041 --json
python3 scripts/cli.py --permit 23655-190148-0V
```

Combine filters as needed. Provide at least one. Use part of the published
address (case insensitive), exact permit number or council reference, or
inclusive issue dates in YYYY-MM-DD form (Australia/Melbourne). Address strings
go to the public API. No match means no entries found with that spelling and
those filters. It doesn't establish that a permit was never issued.

- Newest issue dates first. The default is 20 records, maximum 100.
  If `partial` is true, narrow the date range. `total` counts register entries.
- Multiple permit numbers and certificates can repeat the same work and AUD
  estimate. Do not sum those costs. Commence-by and complete-by dates are
  deadlines. They do not confirm progress. A null value means unknown.
- `latest_data` is the City's dataset processing time. Lodgements can lag.
  Check `warnings` for processing older than seven days or future issue
  dates in the returned records. Retrieval times are UTC.

## Access and attribution

Credit [City of Melbourne, Building permits](https://data.melbourne.vic.gov.au/explore/dataset/building-permits/)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and indicate
changes. This skill filters the register and adds coverage and date warnings.
[robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated
access to this path (`/api/`). Check that your use is allowed.

See [source notes](references/source-notes.md) for the API and test details.
