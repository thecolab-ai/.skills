---
name: nz-international-students
description: "Look up annual international fee-paying student counts in New Zealand by region and provider type or selected citizenship and education sector, including schools, universities and private training establishments, from Education Counts Export Education Levy statistics. Excludes domestic students, visa data and individual providers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.educationcounts.govt.nz/statistics/international-students-in-new-zealand"
  thecolab.allowed_domains: "www.educationcounts.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ international fee-paying students

Read the Region or Citizenship sheet of the Ministry's [Export Education Levy full-year workbook](https://www.educationcounts.govt.nz/statistics/international-students-in-new-zealand). Output is JSON.

```bash
python3 skills/nz-international-students/scripts/cli.py --json
python3 skills/nz-international-students/scripts/cli.py --region Auckland --json
python3 skills/nz-international-students/scripts/cli.py --year 2016 --region "Otago Region" --json
python3 skills/nz-international-students/scripts/cli.py --year 2024 --citizenship "South Korea" --json
```

Omit the year for the latest full NZ calendar year published. The default includes every Region column. Manawatū–Whanganui matches the published Manawatu-Wanganui label. Use an exact region name, ignoring case and optionally omitting the final word Region. Special columns are Total, Unknown and Extramural. Extramural includes offshore students. School location and tertiary delivery site determine region.

- For citizenship use `--citizenship` without `--region`. China, South Korea, Vietnam and USA match the workbook’s longer or alternative names. Quote the published citizenship and sector. The Ministry selects countries separately by sector. Missing combinations are unknown. There is no all-sector country total. Do not combine subtotals.
- For regional counts quote the year, region, sector and provider type with the count of international fee-paying students. Keep funded and unfunded private training establishments separate. Use the published Total across all sectors row and Total column. Students may appear in multiple regions or subsectors, and totals include unknowns.
- This series covers the levy population only. Other international enrolment series can differ. The Ministry reports rounding to the nearest five. A published zero can reflect rounding. Unfunded collections changed in 2018 and 2019, limiting comparisons.
- Report partial results, skipped cells and rounding warnings. Include the workbook URL, latest available year (`latest_data`), page update date and UTC retrieval time. See [source notes](references/source-notes.md).

© Crown, Ministry of Education. Extracted and reformatted under [CC BY 4.0 with exclusions](https://www.educationcounts.govt.nz/site-info/privacy). Separate terms can apply to specific material, third-party work, logos, site design and imagery.
