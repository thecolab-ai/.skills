---
name: tas-libraries
description: "Find Libraries Tasmania branches and regular weekly opening hours in Tasmania, Australia. Includes local notes and address, with a separate holiday hours bulletin. No live open-now status, catalogue search or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Libraries Tasmania"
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
  thecolab.source_url: "https://libraries.tas.gov.au/locations/"
  thecolab.allowed_domains: "libraries.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Libraries Tasmania

Use the [directory](https://libraries.tas.gov.au/locations/) to get a branch ID, then use that exact ID for the address, regular week and any hours note. Each command makes one public request. Allow at least 10 seconds between requests per [robots.txt](https://libraries.tas.gov.au/robots.txt).

```bash
python3 skills/tas-libraries/scripts/cli.py branches --json
python3 skills/tas-libraries/scripts/cli.py hours currie-library
python3 skills/tas-libraries/scripts/cli.py holidays --json
```

All commands support `--json`. Keep split shifts and closure notes intact. Times are local to Tasmania (Australia/Hobart, AEST or AEDT). The [holiday bulletin](https://libraries.tas.gov.au/holiday-hours/) gives a date range, named locations with exceptions and a separate rule for other locations. Quote the published period. Other dates and temporary changes are unknown. Never infer that a branch is open now.

JSON gives `results` and `meta` with the URL, publisher, retrieval time in UTC, record count and paging flag. `latest_data` is the page modification timestamp. It can predate changes to an embedded list and does not establish when staff verified hours. See [source notes](references/source-notes.md) for parsing and errors.

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi) permits non-commercial downloading, printing and reproduction with attribution to the copyright owner and source location. Other uses require permission unless separately licensed.
