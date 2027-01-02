---
name: ballarat-pet-registrations
description: "Look up annual cat and dog registration counts by suburb and year in Ballarat, Victoria, Australia. Returns the City of Ballarat register totals as published. Excludes fees, individual animals and owner records."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "ballarat"
  thecolab.category: "government"
  thecolab.source_owner: "City of Ballarat"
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
  thecolab.source_url: "https://data.ballarat.vic.gov.au/explore/dataset/annual-animal-registrations-by-suburb/"
  thecolab.allowed_domains: "data.ballarat.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ballarat Pet Registrations

Read [City of Ballarat Annual Animal Registrations by Suburb](https://data.ballarat.vic.gov.au/explore/dataset/annual-animal-registrations-by-suburb/)
from this directory. The numbers count registrations. They cannot establish
the number of pets currently living in a suburb.

```bash
python3 scripts/cli.py --suburb 'Soldiers Hill' --json
python3 scripts/cli.py --suburb Wendouree --year 2025 --json
```

- Supply the exact suburb name, ignoring case. Omit the year for all
  years with published counts, newest first. The council says periods
  typically begin in mid-April. Preserve the source year label. The latest
  year may be incomplete even when both species have reported counts.
- Report `cats` and `dogs` separately. Nulls, omitted years and unmatched
  suburbs leave counts unknown. Only a published zero means zero.
- Include the source URL, register modification time (`latest_data`),
  UTC retrieval time, `returned_years` and `register_rows`. Report
  `partial`, any `missing_counts`, the latest-year caveat, any
  `older_than_previous_year` warning and any register-wide `skipped_count`
  with one-based export positions. Years use Australia/Melbourne.

Credit City of Ballarat, Annual Animal Registrations by Suburb,
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The CLI filters and groups the source rows by year.
[robots.txt](https://data.ballarat.vic.gov.au/robots.txt) disallows automated
access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for coverage and errors.
