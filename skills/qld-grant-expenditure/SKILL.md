---
name: qld-grant-expenditure
description: "Search Queensland, Australia government expenditure on grants, frontline services and other assistance by keyword and financial year since 2021-22. Shows published cash payments and funding agencies. No open rounds or entitlement checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "government"
  thecolab.source_owner: "Queensland Treasury"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/queensland-government-investment-portal-expenditure-data-consolidated-view"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland grant and assistance expenditure

Use the [consolidated Queensland Government Investment Portal dataset](https://www.data.qld.gov.au/dataset/queensland-government-investment-portal-expenditure-data-consolidated-view)
for a specific historical financial year from 2021-22. Run from this directory.

```bash
python3 scripts/cli.py 2024-25 "Palm Island Digital Service Centre"
python3 scripts/cli.py 2023-24 Brisbane --page 2 --json
```

- The portal searches across indexed fields, including ones omitted from
  output. A keyword can match the purpose or service area. Check the
  actual entity, programme and assistance type before describing a match.
  A zero count is limited to this query and consolidated file.
- Each response covers at most 25 rows. Give the page and total. If
  `paging_complete` is false this response is partial. Follow `next_page`
  with the same query until null to read the rest. The last page alone
  remains partial if earlier pages exist.
- Report `Financial year expenditure` as cash paid in AUD in the named
  July–June year (Queensland, AEST). Keep agreement-to-date funding and
  notes separate. Preserve text amounts as printed. Blank and null values
  are unknown. Payments to individuals can be aggregated for privacy.
- Cite the financial year (`latest_data`), resource URL and UTC retrieval
  time. The resource modification timestamp has no stated zone and does
  not date the payments. Consolidated releases can lag agency files.
  Programme and agency changes limit comparisons. This excludes applications,
  future funding and budgets. See [source notes](references/source-notes.md).

Credit the funding agency and Queensland Government via Queensland Treasury.
The [register](https://www.data.qld.gov.au/dataset/queensland-government-investment-portal-expenditure-data-consolidated-view)
uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Link the
licence and note keyword filtering and column selection.
[robots.txt](https://www.data.qld.gov.au/robots.txt) disallows automated access to this path.
Check that your use is allowed.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
