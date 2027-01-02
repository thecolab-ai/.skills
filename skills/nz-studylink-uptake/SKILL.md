---
name: nz-studylink-uptake
description: "How many students in New Zealand get a Student Allowance or borrow through the Student Loan scheme (StudyLink), and how many dollars: fees, course-related costs, living costs, accommodation, averages, and students who get both. Year to date compared with the same months of earlier years back to 1999, with breakdowns by provider type (university, Te Pūkenga/polytechnic, wānanga, private), age, gender, ethnicity, residence and circumstances. Not repayments, balances or interest (IRD), not eligibility, payment rates or one person's application, not figures for a named university."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/studylink/index.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# StudyLink: Student Allowance and Student Loan uptake

How many students are supported and how much is paid or borrowed, from the Ministry of Social Development's
[StudyLink statistics](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/studylink/index.html).

```bash
python3 skills/nz-studylink-uptake/scripts/cli.py overview --json
python3 skills/nz-studylink-uptake/scripts/cli.py loan --json
python3 skills/nz-studylink-uptake/scripts/cli.py allowance --trend
python3 skills/nz-studylink-uptake/scripts/cli.py loan --release Dec-25 --year 2025 --json
python3 skills/nz-studylink-uptake/scripts/cli.py breakdown --scheme allowance --by ethnicity --json
python3 skills/nz-studylink-uptake/scripts/cli.py breakdown --scheme loan --by provider-dollars --year 2026
python3 skills/nz-studylink-uptake/scripts/cli.py releases
```

- `overview`: students in either scheme, in each and in both, with MSD's change on the year before.
- `loan`: fees, course-related costs, living costs, refunds and administration charges. Students, dollars, averages.
- `allowance`: the allowance and the accommodation part. Students, dollars, averages.
- `breakdown`: `--by provider`, `provider-dollars`, `age`, `gender`, `residence` or `ethnicity` for either
  scheme, and `circumstances` or `relationship` for the allowance.
- `releases`: every quarterly release since March 2022 and its files.

The newest year and the same months of the year before are given, unless `--year` or `--trend` is used.

## Reading the answer

- **Figures are year to date.** `covers` says which months. A September release counts January to September in
  every year, so do not call it a full year. For whole years use the December release: `--release Dec-25`.
- Do not subtract one release from another to get a quarter. The same students are in both.
- Do not add the two schemes. Many students are in both. `overview` has the published combined count.
- Components overlap too. A student borrowing for fees and living costs is in both rows but once in `Total`.
- Provider is a type, such as University, not a named institution. "PTE/University" is students at both types.
- Averages are MSD's, for the months covered. They are not what one student is entitled to.
- `null` with `..._withheld` is suppressed or unreadable, never zero. `zero_rows_left_out` counts rows that are
  zero in every year shown.

Loan balances, repayments, interest and overdue debt come from Inland Revenue and are not here. For who can get
support, link to [StudyLink](https://www.studylink.govt.nz/).

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the
Ministry of Social Development and give the file link in `source_url`.

Files, traps and the dashboard check: `references/source-notes.md`. Code: `scripts/cli.py`, with
`scripts/msd_files.py`, `scripts/msd_workbook.py` and `scripts/pdf_text.py`.
