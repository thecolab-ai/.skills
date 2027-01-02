---
name: nz-iawai-water-alerts
description: "Check the New Zealand Smart Water alert level and headline displayed for IAWAI customers in Hamilton City or Waikato District. Excludes Waikato Waters, boil water notices, address eligibility and individual permissions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Smart Water (IAWAI)"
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
  thecolab.source_url: "https://www.smartwater.org.nz/alert-levels"
  thecolab.allowed_domains: "www.smartwater.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Smart Water alerts for IAWAI

Look up one service area on [Smart Water](https://www.smartwater.org.nz/alert-levels).
Run from this skill folder.

```bash
python3 scripts/cli.py hamilton
python3 scripts/cli.py waikato --json
```

- `hamilton` means Hamilton City. `waikato` means **Waikato District**. Both apply only to IAWAI customers. Waikato Waters has a [separate alert map](https://www.waikatowaters.co.nz/en/our-water/find-my-alert-level).
- Full area labels such as `"Hamilton City"` and `"IAWAI – Waikato District"` also work.
- Give the area, displayed label and short headline together. Preserve times in Pacific/Auckland. Keep “Save wai” as displayed. Never infer unrestricted use, apply alternate days to an address, or decide whether an activity is permitted.
- Link the area page (`meta.source_url`) and full conditions (`level_url`). For details, attribute `published_sections` to Smart Water and keep the heading and any qualifications together. Some commercial text explicitly refers to different levels. Do not present it as a current restriction. This lookup cannot establish the supplier at an address or drinking water safety.
- **Update date unknown.** Report the UTC retrieval time and keep the warning that present enforcement is unknown. A failed or conflicting lookup means unknown, even if a past result is available.

The [Smart Water site](https://www.smartwater.org.nz/) states all rights reserved.
No separate reuse licence was linked from the checked pages. Attribute and
link to Smart Water. MIT applies to the code only. See [source notes](references/source-notes.md).
