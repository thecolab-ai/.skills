---
name: nt-bus-alerts
description: "Read Northern Territory public and school bus alerts in Australia, including Darwin and Alice Springs holiday service changes, fare notices and route updates. No live tracking, trip planning or confirmation that a bus will run."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://nt.gov.au/driving/public-transport-cycling/public-buses/alerts-and-route-changes"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory bus alerts

Run from the skill folder with Python 3.10+ and network access.

```sh
python3 scripts/cli.py public
python3 scripts/cli.py public --json
```

- Choose `public` (default) or `school`. Read the full government listing.
  Each result is one notice section. Keep its title and all general lines
  with the relevant region or subgroup in `entries`. Include source links.
- Give the source URL, page modification date, age in days, retrieval
  time (UTC) and dates as printed. NT times are ACST, UTC+09:30 year-round.
  The page may be old or include past or upcoming changes. Whether a
  service runs on a particular date remains unconfirmed.
- Report section counts and skipped items. Exit 2 means invalid input or
  no notices listed. An empty listing gives no assurance of normal service.
  Access restrictions (4), network errors (5) or changed format (6) mean
  alerts are unknown. The site can refuse cloud servers.
  Try a home connection if blocked.

The [NT Government copyright statement](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence
identified for these pages. No general commercial reuse. MIT covers code.
See [source notes](references/source-notes.md).
