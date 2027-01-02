# Source notes

- Primary owner: Marlborough Lines Limited
- Primary source: https://www.marlboroughlines.co.nz/upcoming-planned-outages
- Declared outbound host: www.marlboroughlines.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Terms

No website terms of use or data licence were found. The [privacy statement](https://www.marlboroughlines.co.nz/privacy-statement)
covers personal information only. [robots.txt](https://www.marlboroughlines.co.nz/robots.txt) disallows `/api/` and
`?format=json`, which this skill does not use. The page itself is allowed.

## The table

- One table with seven columns: Date, Area, Streets/Bays Affected, Time, Customers Affected, Reference, Reason. It is
  copied into the page from the company's own spreadsheet. There is one page and no paging.
- Dates look like "Thursday 7th January". The skill tries last year, this year and next year and keeps the one where the
  weekday fits, within 60 days back and 200 days ahead. If none fits, the row is skipped and named.
- Times look like "8:30am-6:00pm" and become New Zealand time with the daylight saving offset. Other wording stays in
  `time_printed` with null `start` and `end`.
- Blank rows separate weeks and are ignored. A table with its headings and no filled row means that nothing is planned.
  A missing table, changed headings or a loading message is an error.
- The sitemap's change date for the page is older than its contents, so it is not used.
- The company's separate live outage map answered HTTP 503 during research and is not read.
