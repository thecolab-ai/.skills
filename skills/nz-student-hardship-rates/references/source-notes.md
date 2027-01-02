# Source notes

- Primary owner: StudyLink, a service of the Ministry of Social Development
- Primary source: https://www.studylink.govt.nz/products/rates/jobseeker-support-student-hardship-rates.html
- Data licence: CC BY 4.0 International
- Declared outbound hosts: www.studylink.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Command | Path |
|---|---|
| `rates` | `/products/rates/jobseeker-support-student-hardship-rates.html` |
| `deductions` | `/products/rates/jobseeker-support-student-hardship-income-deduction-table.html` |
| `rules hardship` | `/products/a-z-products/jobseeker-support-student-hardship/index.html` |
| `rules break` | `/in-study/break-between-study.html` |
| `rules income` | `/in-study/income/income-for-jobseeker-support-student-hardship.html` |
| `rules parental-test` | `/products/a-z-products/18-19-year-olds.html` |
| `rules emergency-benefit` | `/products/a-z-products/emergency-benefit.html` |
| `rules shared-care`, `rules health-condition` | sub-pages of the `hardship` page |

[robots.txt](https://www.studylink.govt.nz/robots.txt) allows these pages. It excludes `/tools-and-calculators/`,
`/search/`, `/about-studylink/contact-us/` and others, which this skill never opens.

## Parsing

- Only `<main>` is read. The Android banner, related links, link lists and MyStudyLink buttons are left out.
- Seven headings each hold one rate table. Columns are found by their "After tax" and "Before tax" headings. A row is
  skipped and named when an amount is missing, or when after tax is more than before tax.
- Partner tables must label each row "Total" or "Each". An unlabelled couple amount is skipped, not guessed.
- The hospital rate is a sentence, not a table. Only its after tax amount is published.
- Deduction tables had 28, 41 and 49 rows in December 2026. The last printed income is where the deduction reaches
  the full rate, so an income above it is reported as "above the last row".
- `page_modified` and `meta.latest_data` are the page's `DC.Date.modified`. The pages also carry a six-month
  `DC.Date.valid` range. It is an automatic review date that has passed on several live pages, so it is not reported.
- Exit 2: unknown situation, table or page. Exit 4: blocked, rate-limited, or the firewall's "Request Rejected" page,
  which the site now and then sends as HTTP 400 to a normal request. Exit 5: unreachable. Exit 6: changed pages.

Fixtures are the live pages of December 2026 with styling, banner and account buttons removed.
