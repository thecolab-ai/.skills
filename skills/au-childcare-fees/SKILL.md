---
name: au-childcare-fees
description: "Check Australia’s latest reported average hourly child care fees by care type nationally and Centre Based Day Care fees by state or territory. No individual centres, vacancies, subsidy rates or family costs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Australian Government Department of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.education.gov.au/early-childhood/about/data-and-reports/quarterly-reports"
  thecolab.allowed_domains: "www.education.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian hourly child care fees

Run from this directory with Python 3.10+, time zone data and internet access.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --state ACT
python3 scripts/cli.py --state AUS --care oshc --json
```

Read the latest [quarterly report](https://www.education.gov.au/early-childhood/about/data-and-reports/quarterly-reports)
on Child Care Subsidy approved services. Report the quarter, AUD per
hour, care type, geography, linked report and UTC retrieval time.
These are reported averages. Individual quotes, places available, fee
caps, subsidy entitlements and family payments are outside scope.
[In Home Care is excluded for privacy](https://www.education.gov.au/early-childhood/about/data-and-reports/quarterly-reports/about).

- Use `--state AUS` for national figures, or NSW, VIC, QLD, SA, WA, TAS,
  NT or ACT for Centre Based Day Care. Only this care type has state
  figures in the charts. Full state and care names also work.
- Use `--care centre`, `family`, `oshc` (Outside School Hours Care) or
  `total` (the national average across included types). Omit both filters
  for all verified figures. The common national centre figure appears once.
  The total may include `annual_comparison`, the department’s published
  change from the same quarter a year earlier.
- Cite returned and total verified figures. When partial, name skipped
  rows and missing categories and describe their fees as unknown.
  The report date retains its source offset. The quarter ends on the
  calendar date in `latest_data`. See [source notes](references/source-notes.md).

Credit Australian Government Department of Education, © Commonwealth
of Australia. [CC BY 4.0 with exclusions](https://www.education.gov.au/using-site/copyright)
covers the fee data and trimmed, reformatted fixtures. Exclusions
include third-party content, logos, the Commonwealth Coat of Arms,
trade marks, images, photographs and material marked otherwise.
[Terms of use](https://www.education.gov.au/using-site/terms-use)
prohibit selling or modifying the site and framing or reformatting
its materials on another website. MIT covers the code.
