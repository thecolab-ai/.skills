---
name: nt-container-depots
description: "Find published Northern Territory 10 cent container deposit depot addresses, hours and mobile collection schedules by community or depot name. Historical NT EPA directory only. Current opening, acceptance and service availability are unknown."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Northern Territory Environment Protection Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://ntepa.nt.gov.au/your-environment/container-deposit-scheme/collection-depots"
  thecolab.allowed_domains: "ntepa.nt.gov.au,nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT container return depots

Read the [NT EPA collection directory](https://ntepa.nt.gov.au/your-environment/container-deposit-scheme/collection-depots)
for historical 10 cent refund listings. **Current service is unknown.** When
verified, the directory was dated October 2025 and included 2022 mobile dates.
Cite the page's update date, source and UTC retrieval time. Do not claim a depot
is open now, accepts a particular container or will visit on a future date.

```bash
python3 scripts/cli.py --find Berrimah
python3 scripts/cli.py --find Milikapiti --json
python3 scripts/cli.py --find Jabiru --json
```

Search section, depot name or location by case-insensitive substring.
Use `--find "Drop N Go"` for both Drop N Go and Drop’N’Go listings. Omit
`--find` for all listings on the single page. Count each mobile location
separately. Some locations have only a community or venue name.
Schedules are printed in local NT time (ACST, UTC+09:30). Retain conditions,
date lists, holiday exceptions and incomplete wording. Do not extrapolate
recurring dates. Null schedule means unknown, including entries marked
Coming soon in `listing_note`.

JSON returns `meta` with directory date (`latest_data`), total and matched
listings, plus `results`. The directory-wide `meta.acceptance_note`, when
present, is historical. Report any `meta.skipped_count` and affected
listings in `meta.skipped`. Errors include exit 2 for invalid input or no match,
4 for blocking or throttling, 5 for network failure and 6 for changed sections,
suspensions or an unverifiable match. See [source notes](references/source-notes.md).

[NT Government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing (private study,
research, criticism or review), express Creative Commons licensing or permission.
No general commercial reuse licence was identified.

The NT EPA robots.txt returned 404 and the nt.gov.au exclusions do not cover the linked copyright page.
