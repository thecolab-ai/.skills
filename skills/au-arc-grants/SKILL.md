---
name: au-arc-grants
description: "Look up Australian Research Council (ARC) grants by project code or search topic in Australia. Returns announced and current funding amounts, scheme, administering organisations, status and funding commencement year. Excludes funding applications, grant advice and full research records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Australian Research Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://dataportal.arc.gov.au/NCGP/API/grants"
  thecolab.allowed_domains: "dataportal.arc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Research Council grants

Use Python 3.10+ from the skill folder. For non-commercial use only.

```bash
python3 scripts/cli.py --search "light rail" --json
python3 scripts/cli.py --search astronomy --page 2 --json
python3 scripts/cli.py --code DP250101888
```

Search plain topic words with the ARC portal's own matching. Matches can
come from fields beyond the returned administrative information. Search
reports announced funding and organisation only. Use `--code` for current
fields, project start and anticipated end. Preserve nulls as unknown.

- Search pages hold up to 20 results. Start at page 1 and follow
  `meta.next_page` until null. `paging_complete` indicates the final page.
  The live order may change between calls.
- Report the grant status with the scheme, AUD figures and organisations.
  An announcement does not confirm acceptance or payment. The funding
  commencement year is scheduled. Project dates are calendar dates.
- Include the source URL and retrieval time in UTC. The portal gives no
  reliable update time. Status and figures may be stale.

© Commonwealth of Australia, Australian Research Council.
[ARC copyright](https://www.arc.gov.au/about-arc/strategies-and-policies/copyright)
states CC BY-NC-ND 4.0 with exceptions. Attribute the ARC, retain the
licence and [disclaimer](https://www.arc.gov.au/disclaimer), and do not
distribute adaptations. See [source notes](references/source-notes.md).
