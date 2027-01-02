---
name: vic-election-funding
description: "Check Victoria, Australia political donation disclosure thresholds, general and new entrant caps, and election funding per vote by financial year. Keeps the Victorian Electoral Commission’s historical and superseded tables separate. No eligibility decisions or calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "government"
  thecolab.source_owner: "Victorian Electoral Commission"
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
  thecolab.source_url: "https://www.vec.vic.gov.au/candidates-and-parties/political-donations/indexation"
  thecolab.allowed_domains: "www.vec.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria election funding and disclosure

Read one financial year from the [Victorian Electoral Commission indexation tables](https://www.vec.vic.gov.au/candidates-and-parties/political-donations/indexation).

```bash
python3 skills/vic-election-funding/scripts/cli.py 2026-27
python3 skills/vic-election-funding/scripts/cli.py 2025-26 --json
python3 skills/vic-election-funding/scripts/cli.py 2018-19 --json
```

Give the year, schedule, item and entire AUD value. Keep the two houses,
per-vote units, member bands, limits and date windows intact. Years begin
on 1 July in Victoria. The page modification date is separate from the
period printed for each item.

**For 2025-26 report both schedules.** One is headed “Values prior to
Part 12 of the Electoral Act being invalidated”. The first table even
shows amounts under that year for caps beginning after June 2026.
Preserve those labels and the date warning in the output. Do not select
an applicable amount, assess eligibility or calculate an entitlement.

Cite the URL, page modification date and UTC retrieval time. The total
counts readable cells across all years. Report missing items, skipped
rows or cells if partial. Only the funding and disclosure tables are covered.

© Victorian Electoral Commission. [VEC legal notice](https://www.vec.vic.gov.au/legal)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for images, photographs, videos, branding and third-party material. Keep
that credit and identify changes. Tables are selected by year and spacing
normalised. See [source notes](references/source-notes.md).
