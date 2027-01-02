---
name: au-international-students
description: "Look up international student numbers in Australia and sector enrolments and commencements for matching months across years or full calendar years. National student visa data only. No visa grants, nationality or provider breakdowns."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Australian Government Department of Education"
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
  thecolab.source_url: "https://www.education.gov.au/international-education-data-and-research/international-student-monthly-summary-and-data-tables"
  thecolab.allowed_domains: "www.education.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# International students in Australia

Use Python 3.10+ and time zone data from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --sector all --json
python3 scripts/cli.py --sector vet --year 2025
python3 scripts/cli.py --annual --sector "Higher Education" --year 2025 --json
```

The [monthly summary](https://www.education.gov.au/international-education-data-and-research/international-student-monthly-summary-and-data-tables)
gives the latest national student headcount, course enrolments and
commencements. Report each measure separately. These are counts from
January through the stated month for students on student visas. A student
can enrol more than once. A commencement is a new course enrolment.

Omit the sector for the national total. Use `--sector` with `higher`, `vet`,
`schools`, `elicos`, `non-award`, `total` or `all` (includes Grand Total).
Full workbook labels such as `Higher Education` and `Grand Total` also work.
Matching ignores case, macrons, quotes and dash styles.

By default, `--year` compares January through the latest reporting month.
For a full calendar year use `--annual`, optionally with `--year`. It defaults
to the latest complete December series. An explicit sector, prior year or
earlier December series downloads the matching Latest data XLSX (about
30 MiB monthly or 14 MiB annual at verification). Only a national row for
the exact period on the summary page includes a headcount. Do not add Grand Total
to sector rows or treat course counts as visa grants.

Cite the Department, source links, selected months, page date and UTC
retrieval time. Report any age warning and partial coverage, including
skipped rows and missing sectors. Counts of expected rows refer to the unfiltered table.
A missing figure is unknown.

© Commonwealth of Australia. The Department's [copyright terms](https://www.education.gov.au/using-site/copyright)
apply CC BY 4.0 except where indicated, excluding third-party content,
the logo, Commonwealth Coat of Arms, trade marks, images and photographs.
Output and fixtures are trimmed and reformatted extracts.
See [source notes](references/source-notes.md).

Robots.txt excludes /search/ and /index.php/search/ but does not disallow the summary and workbook paths.
