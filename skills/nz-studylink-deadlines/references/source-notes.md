# Source notes

- Primary owner: StudyLink, a service of the Ministry of Social Development
- Primary source: https://www.studylink.govt.nz/about-studylink/news/index.html
- Data licence: CC BY 4.0 International
- Declared outbound hosts: www.studylink.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Use | Path |
|---|---|
| Current news | `/about-studylink/news/index.html` |
| Archive by publication year | `/about-studylink/news/index-YYYY.html`, 2025 and 2026 in December 2026 |
| Notices | `/about-studylink/news/YYYY/<name>.html` |
| When to apply | `/products/a-z-products/student-loan/index.html` and `/products/a-z-products/student-allowance/index.html` |
| Usual income declaration | `/in-study/income/how-income-affects-student-allowance.html` and `/in-study/income/income-for-jobseeker-support-student-hardship.html` |

StudyLink publishes a notice one to five weeks before each public holiday. The archive years come from the links on the
current news page. The site's XML sitemap dates from 2017 and is not used.
[robots.txt](https://www.studylink.govt.nz/robots.txt) allows these pages. It excludes `/tools-and-calculators/`,
`/search/`, `/about-studylink/contact-us/` and others, which this skill never opens.

## Parsing

- All 13 holiday notices of 2025 and 2026 were read and compared with their pages. Christmas and Easter use tables,
  King's Birthday, Labour weekend and Waitangi 2025 use sentences, and Matariki and Waitangi 2026 only say that nothing
  changes.
- Sections are told apart by their heading: payments, declaring income, and offices or contact centres. The standing
  paragraph on online services is left out. Any other section is returned under `other`.
- A sentence with a date that fits no known wording is named in `not_read`, and its text stays in `payment_notes` or
  `declare_notes`.
- `closed` takes single dates only. A line about opening again, or a span such as "from 28 December to 4 January", is
  named in `not_read`.
- `apply-date` stops with the error when no date was found and a likely notice could not be opened. An older date found
  behind an unread notice comes with a warning.
- Dates without a year take the one that fits the printed weekday and lies from 60 days before to 300 days after the
  publication date. A weekday that does not match gives `date: null`.
- `meta.latest_data` is the publication date of the newest notice in the answer. `page_modified` is the page's
  `DC.Date.modified`, which can be much later: the 2025 Christmas notice was edited in December 2026.
- One 2026 archive entry has 2025 in its address and leads to the 1 April 2026 notice. Notices that lead to the same page
  are returned once.
- Exit 2: unknown holiday, year or notice. Exit 4: blocked, rate-limited, or the firewall's "Request Rejected" page,
  which the site now and then sends as HTTP 400 to a normal request. Exit 5: unreachable. Exit 6: changed pages.

Fixtures are live pages of December 2026 with styling and banner removed. Product and income pages keep one section.
