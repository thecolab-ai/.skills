---
name: nz-telco-switching
description: "How many New Zealanders switch mobile or broadband provider, and how satisfied they were with the switch, from the Commerce Commission's six-monthly surveys of households and small businesses. Also the share who change plan with the same provider, and the average number of mobile numbers ported each month. Use for telco churn, switching rates or number porting in NZ. Not for which provider or plan to choose, prices, coverage, outages, provider rankings or how to switch."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz/about-us/research/telecommunications-research/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand telco switching

Reads the Commerce Commission's consumer satisfaction reports and its annual
Telecommunications Monitoring Report.

```bash
# Share who changed provider, and how satisfied they were
python3 scripts/cli.py switching
python3 scripts/cli.py switching --customers residential --service broadband --json
python3 scripts/cli.py switching --customers sme --report jul-dec-2025
# Share who changed plan but stayed with the same provider
python3 scripts/cli.py plans --customers residential --service mobile
# Mobile numbers moved between networks, monthly average
python3 scripts/cli.py porting
# Reports and links
python3 scripts/cli.py reports
```

`--customers` is `residential`, `sme` or `all`. `--service` is `mobile`, `broadband` or `all`.
Every command takes `--json`. A survey answer takes a few seconds: it reads a 70 page PDF.

## Three different measures

Keep these apart when you answer:

- **Switching** is the share of people surveyed who changed provider in the last 12 months.
- **Plans** is the share who changed plan and stayed with the same provider.
- **Porting** counts phone numbers moved between networks. People can switch without keeping
  their number, and one business can port many numbers. It covers an older year than the surveys.

## Reading the answer

- Each survey runs for six months and asks about the previous 12 months. Waves overlap:
  do not add them or call one "the rate for six months".
- Satisfaction is the share giving 4 or 5 out of 5, asked only of those who made the change.
  Give `respondents` with it. For small businesses that is often 60 to 80 people.
- `percent: null` means the question was not asked in that wave.
- Give the survey period (`latest_data` is its last day). Each report repeats the two waves before it.
- Earlier plan-change figures were revised in the January to June 2026 report. Quote one report, not a mix.
- If `meta.partial` is true, say what `skipped_reasons` lists.

Reports before `jul-dec-2025` are slides without these tables. Asking for one ends with
exit code 7 and its link. Other exit codes: 2 bad choice, 4 blocked, 5 network failure,
6 changed page or report.

For industry connection counts, revenue and the questionnaire's own churn series use
`comcom-connectivity-map`.

Reuse: Commerce Commission material is [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/)
unless marked as a third party's. Credit the Commission and, for the surveys, Insights HQ.
Quote figures, not the report's charts or pages.

Page structure and checks: `references/source-notes.md`.
