---
name: au-batteries-direct
description: "Search Australian Batteries Direct for battery packs and chargers, then check a product ID for GST-inclusive AUD price, selling unit, voltage, capacity and dimensions when listed. No stock estimates or compatibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Batteries Direct"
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
  thecolab.source_url: "https://batteriesdirect.com.au/"
  thecolab.allowed_domains: "batteriesdirect.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Batteries Direct Australia

Search for a single term of 2–40 letters, numbers or hyphens. Read
a specific pack or charger by numeric ID. Use the actual product model
and label before quoting a price.

```bash
python3 skills/au-batteries-direct/scripts/cli.py search cr2032
python3 skills/au-batteries-direct/scripts/cli.py product 27133 --json
python3 skills/au-batteries-direct/scripts/cli.py product 28124
python3 skills/au-batteries-direct/scripts/cli.py product 27013
```

Search returns cards from one page with optional previews, prices and links.
Matches can be broad and text can be truncated. No published search total
or page control was seen. JSON reports the returned count and null for
total and paging_complete. GST is unknown on search cards.
Report partial results with skipped_count and the skipped product IDs or
card positions. Category links alone do not count as product matches.

Product returns one listing, including the stated GST-inclusive price,
selling unit if supplied, and selected technical fields in source units.
A product with a verified model but no description has a null title.
Dollar signs are interpreted as AUD from the Australian store context.
Preserve separate weight labels exactly. Do not infer price per cell,
pack contents, compatibility, stock or shipping. Missing fields are
unknown. Link to the product for warnings. This lookup omits safety text.

Meta gives source URL, UTC retrieval time, scope and counts. No source
update dates are shown. Exit 2 invalid input, no matching product cards or missing product,
4 blocked, 5 network failure, 6 unverifiable, changed or paginated result.

© Batteries Direct, all rights reserved. No open licence or separate
site use terms found. The [FAQ](https://batteriesdirect.com.au/pages/faq.html)
says unavailable items may be back ordered. Check permission for reuse.
See [source notes](references/source-notes.md).
