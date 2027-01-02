---
name: au-ndis-active-providers
description: "Look up active registered NDIS provider counts in Australia by quarter, participant state and service district, primary disability, age band and support class. Includes only agency-managed payments. No provider names or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "National Disability Insurance Agency"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://dataresearch.ndis.gov.au/datasets/provider-datasets"
  thecolab.allowed_domains: "dataresearch.ndis.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Active registered NDIS providers

Use the [NDIA provider datasets](https://dataresearch.ndis.gov.au/datasets/provider-datasets)
to look up distinct counts for one quarter. Run from the repository root.

```sh
python3 skills/au-ndis-active-providers/scripts/cli.py --state NSW --district Sydney
python3 skills/au-ndis-active-providers/scripts/cli.py --state SA --district "Barossa, Light and Lower North" --disability Autism --json
python3 skills/au-ndis-active-providers/scripts/cli.py --quarter 2026-06 --state VIC --age "65+" --support Core --json
python3 skills/au-ndis-active-providers/scripts/cli.py --state Victoria --age "35–44" --breakdown support
```

- Omit filters for the latest national total. Use exact published labels,
  ignoring case, accents, quotes and dash variants. Full state names and
  age ranges like `35–44` also work. Each omitted dimension uses the source's ALL row. Unknown
  labels give available choices. A missing combination means unknown.
  The export has no independent row count. Coverage checks can miss
  individual omissions where providers overlap.
- Use `--breakdown` with one unfiltered dimension (`state`, `district`,
  `disability`, `age` or `support`) to return its published groups separately,
  excluding ALL. A missing group has no reported count.
- Report any partial data warning with `meta.skipped_count` and the affected
  groups in `meta.skipped_records`. No match after skips exits 6.
- State and service district refer to where participants live. Disability
  is the participant's reported primary group. Age bands refer to age at
  payment. Support classes are Core, Capital and Capacity Building.
- Report the quarter end, filters, source URL and UTC retrieval time.
  Count only registered providers paid by NDIA for agency-managed
  participants in that quarter. A provider can appear in many groups.
  **Never add the counts.** No provider names or present availability.
- `--quarter` takes the end month YYYY-MM of a linked release. The
  [data disclaimer](https://dataresearch.ndis.gov.au/public-data-sharing/data-disclaimer)
  explains that privacy protections may modify data.

© National Disability Insurance Scheme Agency 2013. The [NDIA copyright
terms](https://dataresearch.ndis.gov.au/copyright) license written material
under CC BY 4.0 with exceptions for logos, trade marks, third-party and
specified material. Credit NDIA and identify extracts. Commercial linking
requires prior written permission. See [source notes](references/source-notes.md).
