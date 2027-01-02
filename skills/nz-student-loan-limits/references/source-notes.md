# Source notes

- Primary owner: StudyLink, a service of the Ministry of Social Development
- Primary source: https://www.studylink.govt.nz/products/a-z-products/student-loan/index.html
- Data licence: CC BY 4.0 International
- Declared outbound hosts: www.studylink.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Key | Path under `/products/a-z-products/student-loan/` | Holds |
|---|---|---|
| `overview` | `index.html` | Who can get a loan, establishment fee, yearly EFTS maximum, age and part-time limits |
| `living-costs` | `living-costs.html` | Weekly maximum and how it combines with a Student Allowance |
| `course-related-costs` | `course-related-costs.html` | Maximum per loan account |
| `compulsory-fees` | `course-fees.html` | Fees rule, pilot training cap, smallest course |
| `efts` | `how-many-loans-you-can-get.html` | 7 EFTS limit and extensions |

The yearly notice is `/about-studylink/news/YYYY/changes-to-payments-from-1-april-YYYY.html`. The 2025 and 2026 notices
exist. StudyLink's news archive starts at 2025. Before 1 April the notice of the previous year is the one in force.

[robots.txt](https://www.studylink.govt.nz/robots.txt) allows these pages. It excludes `/tools-and-calculators/`,
`/search/`, `/about-studylink/contact-us/` and others, which this skill never opens.

## Parsing

- Only `<main>` is read. The Android banner, related links, link lists and MyStudyLink buttons are left out.
- Each limit has a sentence pattern and the heading it must stand under. A sentence that no longer matches is named in
  `meta.missing` and the other limits are still returned. When none match, the answer is exit 6.
- The overview repeats the living costs and course-related costs figures. A difference becomes a warning.
- `page_modified` is the page's `DC.Date.modified`. `meta.latest_data` is the newest of those dates in the answer.
  The pages also carry a `DC.Date.valid` range six months long. It is an automatic review date that has passed on several
  live pages, so it is not reported.
- The news table of the 1 April notice also lists Student Allowance rates. Only the row that starts with
  "Student Loan living cost component" is read.
- Exit 4: blocked, rate-limited, or the firewall's "Request Rejected" page, which the site now and then sends as HTTP 400
  to a normal request. Exit 5: unreachable. Exit 6: moved, cut off or reworded pages.

Fixtures are the live pages of December 2026 with styling, banner and account buttons removed.
