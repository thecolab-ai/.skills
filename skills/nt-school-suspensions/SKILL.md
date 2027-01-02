---
name: nt-school-suspensions
description: "Look up Northern Territory, Australia government school suspension figures by region for 2025 and semester 1 of 2026. Returns individual students suspended, average enrolments and published percentages where available. Excludes incident counts, individual schools and non-government schools."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "education"
  thecolab.source_owner: "Northern Territory Department of Education and Training"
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
  thecolab.source_url: "https://data.nt.gov.au/dataset/school-suspension-semester-1-2026-by-region"
  thecolab.allowed_domains: "data.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT school suspensions

Read one published period from this directory using Python 3.10+ and network access.

```bash
python3 scripts/cli.py --period 2026-s1 --region "NT Total" --json
python3 scripts/cli.py --period 2025 --region "Big Rivers"
python3 scripts/cli.py --period 2025-s1 --region Darwin --json
python3 scripts/cli.py --period 2025-s2
```

- Select the full year 2025, either 2025 semester, or semester 1 of 2026. These are historical releases. Omit the region for the full workbook. Period codes and region names ignore case, accents, quotes and dash styles. A label such as "Semester 1 2026" also works. Choose Barkly, Big Rivers, Central, Darwin, East Arnhem, Top End or NT Total.
- Report the average enrolment over the period, individual students suspended at least once and published proportion as a percentage of average enrolment. Multiple suspensions of one student count once. A student can appear in more than one region. Use the published NT total. Never sum regions or semesters to get unique students. For semester 1 of 2025, cite `meta.summary_url` for the NT total, percentages and figures date. The NT total is from the PDF only, so `sheet_row` is null.
- If the semester 1 2025 PDF cannot be verified, the workbook still supplies regional enrolment and suspension counts. Report the partial warning and leave percentages, the NT total and the figures date unknown. A request for just the NT total returns an error in this case.
- Figures are indicative and may be revised. Cite the source URL, period (`latest_data`), figures date where known, portal update date and UTC retrieval time. Reporting dates are NT local calendar dates (ACST). Quote returned and total counts. If partial, identify all skipped or missing rows.

Credit the Northern Territory Department of Education and Training. The [2025 full year and second semester](https://data.nt.gov.au/dataset/school-suspensions-2025-by-region) and [first semester](https://data.nt.gov.au/dataset/school-suspensions-semester-1-2025-by-region) carry [Creative Commons Attribution](http://www.opendefinition.org/licenses/cc-by). The skill filters and reformats published figures. [Semester 1 of 2026](https://data.nt.gov.au/dataset/school-suspension-semester-1-2026-by-region) specifies no licence. The linked [NT copyright notice](https://nt.gov.au/page/copyright-disclaimer-and-privacy) restricts reuse to permitted fair dealing or an express Creative Commons licence. Obtain permission for other uses including commercial reuse. See [source notes](references/source-notes.md).

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
