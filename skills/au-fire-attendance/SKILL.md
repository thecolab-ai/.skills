---
name: au-fire-attendance
description: "Look up annual Australian structure fires, bush and grass fires, rescues, false alarms and other incidents attended by state or territory. Includes published landscape fire rates and coverage notes. No live incidents or response times."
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
  thecolab.source_url: "https://www.pc.gov.au/ongoing/report-on-government-services/emergency-management/emergency-services/"
  thecolab.allowed_domains: "www.pc.gov.au, assets.pc.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fire and emergency incident attendance

Read Table 9A.6 of the Productivity Commission’s
[Report on Government Services](https://www.pc.gov.au/ongoing/report-on-government-services/emergency-management/emergency-services/).
Use AU for the published national figures or a state or territory name or code.
Select a July–June financial year in the latest ten-year table.

```bash
python3 skills/au-fire-attendance/scripts/cli.py AU
python3 skills/au-fire-attendance/scripts/cli.py VIC --year 2022-23 --json
python3 skills/au-fire-attendance/scripts/cli.py QLD --json
python3 skills/au-fire-attendance/scripts/cli.py "New South Wales" --year 2019/20 --json
```

- Report the jurisdiction, financial year and counts of reported primary
  incidents attended. Keep each label with its group. Totals, breakdowns,
  rescue incidents and extrications overlap. Never sum across categories.
  The overall incident total has no parent group. All counts fit on one page.
- The landscape fires row includes the published `rates` per 100,000 people
  and, where available, per 100,000 hectares. Quote the denominator. The
  latest year in the 2026 report has only the population rate.
- Retain the relevant table notes. Reporting scope differs. Major fires
  can be counted as one incident regardless of scale. NSW road crash
  rescues cover multiple agencies. Victoria’s 2022-23 and 2023-24 data
  are incomplete. Even national totals may have limited coverage.
- Preserve zero. Null counts have a marker such as `na` for unavailable.
  `unknown_counts` counts such cells. `skipped_count` and `skipped` identify
  unreadable observations separately from published `na` markers.
  A full table does not mean full
  coverage of actual incidents.
- Cite the workbook URL, release date, Table 9A.6, selected year and
  retrieval time in UTC. `latest_data` is the latest financial year,
  also the default. Release dates are checked against Sydney time.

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
