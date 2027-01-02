---
name: au-employment-projections
description: "Find Australian national employment projections for occupations by title, ANZSCO or OSCA code. Shows baseline, five-year and ten-year levels and changes, with skill levels where listed. Model estimates only. Excludes regional forecasts, job ads and vacancies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Jobs and Skills Australia"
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
  thecolab.source_url: "https://www.jobsandskills.gov.au/data/employment-projections"
  thecolab.allowed_domains: "www.jobsandskills.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian employment projections by occupation

Look up national numbers of employed people in the latest detailed
[Jobs and Skills Australia workbook](https://www.jobsandskills.gov.au/data/employment-projections).
Run from this directory.

```bash
python3 scripts/cli.py ANZSCO --occupation 12
python3 scripts/cli.py OSCA --occupation "registered nurses" --json
python3 scripts/cli.py OSCA --occupation 2990
python3 scripts/cli.py ANZSCO --occupation total --json
```

Choose the requested classification explicitly. ANZSCO and OSCA codes
and group definitions differ. Use an exact one-to-four-digit code or
a case-insensitive title substring. “&” matches “and”. Omit `--occupation`
for the occupation sheet. Use `--occupation total` for the published
Australian total on the major group sheet (`is_total` true, no code or
skill level). Broader groups overlap their
subgroups. Do not sum them. NFD means not further defined. For four-digit
groups with several skill levels, the workbook shows the most common one.

Report the classification, occupation, national scope and all three months.
`latest_data` is the February baseline from the trended labour force series.
`projected_months` are five and ten years later. Calendar months have no
time zone. Retrieval time is UTC. Employment levels and changes are in
**thousands of people**. Each percentage is the total change from baseline,
not an annual rate. A null percentage means the baseline was zero.

These Victoria University projections for Jobs and Skills Australia depend
on economic, demographic and labour supply assumptions. They are indicative.
The agency says the model does not yet include impacts of generative AI
and other emerging technologies. Avoid inferring vacancies or shortages.
Include any stale warning, returned and total row counts and skipped rows
in the answer. A miss with partial data covers only the verified rows.

Credit **© Commonwealth of Australia**, Jobs and Skills Australia, and
link to the workbook. The [copyright and disclaimer](https://www.jobsandskills.gov.au/copyright-and-disclaimer)
apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions
for third-party material, the Coat of Arms, trade marks, images and photos.
The site also specifies conditions for linking and framing. This lookup
selects and rounds figures as described in the [source notes](references/source-notes.md).

Jobs and Skills Australia robots.txt excludes dashboards but allows these release pages and downloads.
