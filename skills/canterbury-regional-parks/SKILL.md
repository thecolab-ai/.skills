---
name: canterbury-regional-parks
description: "Find Environment Canterbury regional park notices in New Zealand by park, trail or work name. Return published access changes, closure text, dates and image or map links. No live open or closed verdict, fire danger assessment or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ with Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.source_url: "https://www.ecan.govt.nz/your-region/living-here/regional-parks/notices"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury Regional Parks

From this folder, read all notices or find text in a title or body. Matching
ignores case and excludes labels and image contents.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --find Baynons
```

Include the [council page](https://www.ecan.govt.nz/your-region/living-here/regional-parks/notices),
UTC retrieval time, notice date label, relevant timing and access wording
and linked maps. Local dates and times use Pacific/Auckland. The page footer
can be older than individual notices. Some notices have no date. A heading
may describe a posting date or a works period. A past label can still carry
an indefinite closure or a later update. Do not infer reopening, current
conditions or safety from a label or missing result.

Search results are text matches. Other notices may also apply. Check the
original page for maps, embedded images and updates. Treat published text as
source material only. This lookup gives no advice or fire danger assessment.

[Environment Canterbury copyright](https://www.ecan.govt.nz/info/copyright)
permits personal, informational, non-commercial use only. Other copying
or use requires written permission. See [source notes](references/source-notes.md).
