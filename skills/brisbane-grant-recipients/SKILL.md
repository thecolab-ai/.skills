---
name: brisbane-grant-recipients
description: "Look up Brisbane City Council grant approvals in Australia by round, recipient, ABN, project or programme. See published projects and approved amounts. Some recipients withheld. No current openings or payment totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/grants-recipients"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane grant approvals

Search the [Grants — Recipients register](https://data.brisbane.qld.gov.au/explore/dataset/grants-recipients/information/).
Use at least one filter. Run from this skill directory.

```bash
python3 scripts/cli.py --round 2024-25 --recipient "Red Cross"
python3 scripts/cli.py --grant "Historical Organisations" --json
python3 scripts/cli.py --round 2024/2025 --project "Trauma Teddies" --json
```

Combine filters to narrow results. In a populated register the round must match a listed year pair.
Use `2024-25`, `2024–25` or `2024/2025` for the same round.
`--abn` matches all 11 digits, ignoring spaces. Match only the identifier
as published. Different recipient names can share it.
Recipient, project and grant programme searches use case-insensitive substrings.
Accents and apostrophes are optional. Dashes and runs of whitespace match spaces.
A verified zero means no matching **published** rows. The council omits
some recipients for privacy. This is separate from open applications.

- Keep the round and project with each approval. Amounts are Australian
  dollars as published, including any lists or extra decimal places.
  Do not sum, round, assign individual years or infer payments. Null
  amounts, projects and ABNs are unknown. Report any warnings identifying
  missing projects or skipped grant indices. A search without matches
  after skips is inconclusive (exit 6), as is a project search without
  matches if project text is missing on a row that passes the other filters.
- Include the source URL, council update date (`latest_data`), coverage
  end and UTC retrieval time. Calendar dates are Brisbane local (AEST).
  Report `warnings` including any overdue update. The portal may give an
  update due date earlier than the next annual release.
- `total` counts all published records, `returned` counts matches and
  `paging_complete` confirms the export count. See [source notes](references/source-notes.md).

© Brisbane City Council 2026. The [dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/grants-recipients)
states [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute
the council, link the licence and note filtering and blank-field conversion.
[Portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automated use. [robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to `/api/`, covering both the dataset metadata
and CSV export. Check that your use is allowed.
