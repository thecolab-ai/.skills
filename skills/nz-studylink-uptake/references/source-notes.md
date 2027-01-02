# Source notes

- Owner: Ministry of Social Development (MSD), which runs StudyLink.
- Authentication: none
- Last verified: 2026-12-30
- Index: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/studylink/index.html
- Archive: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/studylink/archive/index.html
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these files.
- Requests: the index and one file. The archive page is read too when `--release` names an older one.

## Files for each release

Releases come out each quarter, about ten weeks after it ends. The archive read here starts at March 2022.
Links are chosen by their words ("January to September 2026"), because file names changed over the years.

| File | Used by |
|---|---|
| Student Support Update, a PDF dashboard | `overview` |
| Student Allowance data file, eight tables from 1999 | `allowance`, `breakdown` |
| Student Loan data file, six tables from 2000 | `loan`, `breakdown` |

## Traps

- Every year in a file covers the same months. A September file gives January to September of each year, so its
  2025 column is not the whole of 2025. The December release gives whole years.
- The sheet must name the same months as the link, and its newest year must match, or the command stops (exit 6).
- Counts are rounded to base 3 separately, so the parts can differ from a total by a few. In 2026 the allowance
  count is 54,891 and the scheme total 54,894. Both are given as published.
- `S` is suppressed. It is returned as `null` with `students_withheld: suppressed`.
- The loan file's "Repayments and refunds" dollars are negative.
- The loan file has no total dollars. The dashboard's chart labels do, rounded to millions, and are not read.
- Percentages are published to whole numbers. Ethnicity percentages leave out students with none recorded.
- The provider types changed. NZIST (Te Pūkenga) began to be broken up on 1 January 2026. "COE" is a college of
  education and "PTE" a private training establishment.

## Dashboard

`overview` reads the text of page 1 with `scripts/pdf_text.py`. The PDF does not tie each number to its label,
so the scheme totals are taken from their sentences and the overlap must fit them within rounding. Unless
exactly one set of printed figures fits, the command stops and links the PDF.
Checked on the March 2024, June 2022, December 2025 and September 2026 dashboards.
