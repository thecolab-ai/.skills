# ACT school term dates

- Primary source: https://www.act.gov.au/__data/assets/word_doc/0006/2827590/ACT-public-school-term-dates-2026-30-web-print-friendly.docx
- Authentication: none
- Last verified: 2026-12-23

The [ACT robots.txt](https://www.act.gov.au/robots.txt) sets `Crawl-delay: 20` for general crawlers. Wait at least 20 seconds between requests to www.act.gov.au, including separate runs.

One GET downloads the five-year DOCX linked from the [ACT Government term dates page](https://www.act.gov.au/living-in-the-act/public-holidays-school-terms-and-daylight-saving). The page separately gives the new student definition and 2026 and 2027 term dates. College exam periods vary by school.

The CLI checks the document heading, modification timestamp, table shape, all years, explicit term numbers and dates. It checks weekdays and ordering before selecting results. The fixed calendar can be revised or superseded. Only 2026 through 2030 are supported. The DOCX modification stamp does not establish a date of effect. This source has no pagination.

The fixture uses the published heading, column labels and 2027 row, with the text runs joined and simplified XML generated in tests. © Australian Capital Territory, CC BY 4.0. Terms in SKILL.md.

Allow two minutes of document clock skew. Skip terms with unverifiable dates or wording and warn by year and term. Overlapping terms still invalidate the calendar.
