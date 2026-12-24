---
name: nz-jucy-campers
description: "Look up New Zealand JUCY and Chill’d rental campervan sleeping capacity and listed features by model, including self-contained labels, beds, toilets and showers. Excludes availability, prices and certification checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "JUCY"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.jucy.com/nz/en/campervans"
  thecolab.allowed_domains: "www.jucy.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# JUCY New Zealand campervans

Read all models on the [NZ campervan page](https://www.jucy.com/nz/en/campervans) in one request after checking the sitemap. Run from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Each model includes a detail link, the number of people it sleeps and the complete list of readable feature labels on its card. Unlisted features are unknown. Sleeping capacity does not establish seating capacity. Keep “Self-contained” and “Child friendly” as marketing labels. This cannot verify certification, camping permission, child restraints, the vehicle assigned, availability or rates.

Report the returned and total counts, skipped cards and partial flag. Include the UTC retrieval time and directory edit date. The date the specifications took effect is unknown. Report the warning for old pages. Unexpected pagination, a blocked request or an unreadable directory is an error.

[Customer terms](https://www.jucy.com/nz/en/terms-and-conditions) link rental conditions to the booking confirmation or last amendment date. © Travvia, all rights reserved. No open licence identified. [Robots](https://www.jucy.com/robots.txt) disallows filter URLs for sleeps, features and best-for. Only the unfiltered directory and NZ sitemap are read.

See `references/source-notes.md`, `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py` for live verification.
