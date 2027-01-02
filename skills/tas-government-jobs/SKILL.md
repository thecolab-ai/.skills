---
name: tas-government-jobs
description: "Search Tasmanian Government jobs in Australia by advertised title or agency. Read the job board’s location labels, employment types, closing dates and links, including employment registers. Excludes applications and confirmation of availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "jobs"
  thecolab.source_owner: "Tasmanian Government, Department of Premier and Cabinet"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "5m"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://careers.jobs.tas.gov.au/jobs/search"
  thecolab.allowed_domains: "careers.jobs.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian Government jobs

Read the [State Service board](https://careers.jobs.tas.gov.au/jobs/search) from the skill directory.

```bash
python3 scripts/cli.py --json
```

Add `--agency "Department of Justice"` for an exact agency label or
`--title "clerk"` for a title substring. Both ignore case and filter locally.
Both filters ignore case and run locally. The site can refuse requests partway through a search on both home and cloud
connections. A full scan worked from Australia. Allow five seconds between pages.

Return each advert's title, link, agency, locations, employment types and
closing time (AEDT UTC+11 or AEST UTC+10). Cite the board and retrieval time.
`deadline_passed` compares that time with the listed deadline. Availability
is unknown. Employment registers can cover future roles. Counts are adverts,
which may cover several positions. The board supplies no snapshot date.
`meta.total` counts all adverts and `returned` counts matches. Report only
complete results. An error on any page invalidates the search.

The [Tasmanian Government copyright notice](https://www.tas.gov.au/codi)
permits downloading, printing and reproducing material for non-commercial
use with acknowledgement of the owner and source. Seek permission for other use.
See [source notes](references/source-notes.md) for limits and errors.
