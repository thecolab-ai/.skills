---
name: au-safety-perceptions
description: "Read Australian survey percentages for feeling safe or unsafe walking alone, at home or on public transport by state or territory and financial year. Includes survey sample sizes and uncertainty. No rankings, crime rates or risk assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Productivity Commission"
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
  thecolab.source_url: "https://www.pc.gov.au/ongoing/report-on-government-services/justice/police-services/"
  thecolab.allowed_domains: "www.pc.gov.au, assets.pc.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Perceptions of safety

Use the National Survey of Community Satisfaction with Policing in
[Report on Government Services, Police services](https://www.pc.gov.au/ongoing/report-on-government-services/justice/police-services/),
Table 6A.23. Choose a state or territory by code or full name. Omit
`--year` for the latest survey. The 2026 workbook covers 2023-24 and 2024-25.

```bash
python3 skills/au-safety-perceptions/scripts/cli.py NT
python3 skills/au-safety-perceptions/scripts/cli.py NSW --json
python3 skills/au-safety-perceptions/scripts/cli.py ACT --json
python3 skills/au-safety-perceptions/scripts/cli.py "South Australia" --year 2023/24 --json
```

- Report these as survey responses only. Method and sample differences
  prevent comparisons between places or years and a national average.
  The Commission marks the data incomplete (`source_complete: false`).
  Preserve notes and warnings. Never infer actual danger or crime rates.
- Each question has four responses. Total safe includes very safe and
  total unsafe includes very unsafe. Quote percent, setting, time,
  sample size and the published 95% margin (`margin_95_pp`, plus or minus
  percentage points). Not applicable has no published margin. Zero
  includes rounded zero. Sample size repeats across responses.
- `partial` flags unreadable cells in the selected results. Keep their
  markers in `unknown`. `skipped_count` and `skipped` identify each affected
  cell once. Never sum percentages or repeated sample sizes.
  All rows returned together, no paging.
- Cite state, selected July–June year (`financial_year`), table, workbook,
  section update date (Sydney calendar) and retrieval time in UTC.
  `latest_data` always identifies the newest year in the workbook.

Credit **Source: based on Productivity Commission data** and identify the
selection and reformatting. The [copyright statement](https://www.pc.gov.au/copyright/)
permits adaptation under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for Commission material. Exceptions include the Coat of Arms, logo and
third-party content. Obtain any required third-party permission and avoid
implying endorsement. The assets host's robots.txt could not be verified.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.

Productivity Commission robots.txt asks for at least two seconds between requests to www.pc.gov.au. Each lookup reads that host once and downloads the workbook from assets.pc.gov.au.
