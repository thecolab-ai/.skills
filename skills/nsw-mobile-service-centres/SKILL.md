---
name: nsw-mobile-service-centres
description: "Find Service NSW Mobile Service Centre visit dates, hours, venues and postcodes in rural and regional New South Wales by town or postcode. Excludes fixed branches and appointment availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "Service NSW"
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
  thecolab.source_url: "https://www.service.nsw.gov.au/mobile-service-centres/all-mobile-service-centre-routes"
  thecolab.allowed_domains: "www.service.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Service NSW mobile visits

Search the [all-routes schedule](https://www.service.nsw.gov.au/mobile-service-centres/all-mobile-service-centre-routes) from this folder.

```bash
python3 scripts/cli.py Brewarrina
python3 scripts/cli.py 2537 --json
python3 scripts/cli.py Guyra --json
```

- Enter a whole town name without regard to case, or a published postcode.
  Quote multiword names. “St.” matches “St” and a venue after a spaced
  dash may be omitted, as in “Wallaga Lake”. Keep the full label in answers.
  For fixed locations use `nsw-service-centres`.
- Report dates, hours and venues as listed. The column heading supplies
  the year. Times are local to the town, generally AEST or AEDT. The
  lookup uses central time for Broken Hill and Lord Howe time for Lord
  Howe Island. Past means the local calendar day has ended.
- Keep unconfirmed locations and warnings. Multiple postcodes in one
  town can limit a postcode search. Quote unusual hours as printed and
  leave the intended time unknown. No visit guarantees or booking checks.
- Include the source URL, page modification and UTC retrieval time.
  Counts are individual visits, including repeats at the same site.
  Report partial schedules with the skipped count, towns and dates.
  A miss with unreadable visits exits 6.

© State of New South Wales (Service NSW) 2025. The [copyright notice](https://www.service.nsw.gov.au/copyright-and-disclaimer)
specifies CC BY 4.0 with exceptions including branding, protected symbols
and third-party works. The lookup and sample select and reformat the
schedule. Retain the credit. See [website terms](https://www.service.nsw.gov.au/terms-of-use)
and [source notes](references/source-notes.md).

Robots.txt excludes /search/ and /search-results, which this lookup does not use.
