---
name: nsw-association-fees
description: "Check NSW, Australia incorporated association fees and form numbers for clubs and non-profits. Includes Tier 1 and Tier 2 annual summaries, late fees, registration and document extracts. No tier assessment or lodgement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Fair Trading"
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
  thecolab.source_url: "https://www.nsw.gov.au/business-and-economy/incorporated-associations/incorporated-associations-forms-and-fees"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW incorporated association fees

Read [NSW Fair Trading’s fees](https://www.nsw.gov.au/business-and-economy/incorporated-associations/incorporated-associations-forms-and-fees)
for the current financial year. Run from the repository root.

```bash
python3 skills/nsw-association-fees/scripts/cli.py --section tier1
python3 skills/nsw-association-fees/scripts/cli.py --section tier2 --json
python3 skills/nsw-association-fees/scripts/cli.py --section documents --json
```

Omit the section for all tables. The choices are `registration`, `changes`,
`tier1`, `tier2`, `agm`, `documents`, `evidence` and `other`.
Tier 1 and Tier 2 refer to financial reporting. Preserve the tier, form,
application conditions and full GST-free AUD fee text. Keep late charges
and conditional waivers with the base amount. Never select a tier, calculate
a charge or infer a due date for the caller. No form downloads or submissions.

Report totals, any partial results and skipped rows, the source link and UTC
retrieval time. `latest_data` is the page revision in NSW local dates.
The page specifies the current financial year without a precise fee change
date. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au.
[NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with
exceptions for State symbols, third-party material and separately restricted
content. Rows are selected, whitespace normalised and columns relabelled.
