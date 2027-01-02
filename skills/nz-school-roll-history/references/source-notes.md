# Source notes

- Publisher: Ministry of Education, republished by Figure.NZ (the Figure.NZ Trust)
- Primary source: https://figure.nz/table/j7qQUtTShcAw5N5R
- Original page: https://www.educationcounts.govt.nz/statistics/school-rolls
- Dataset checked: School Roll Returns: Time Series Data for Trend Analysis 2026 (Corrected), and Number of Schools: Time Series Data for Trend Analysis 2026
- Outbound host: figure.nz
- Authentication: none
- Last verified: 2026-12-30

## Addresses

| Table | Page checked last | Released |
|---|---|---|
| Student roll by territorial authority 1996-2026 | https://figure.nz/table/j7qQUtTShcAw5N5R | November 2026 |
| Number of schools by territorial authority 1996-2026 | https://figure.nz/table/vLrLdebD46LV8Sdz | November 2026 |

`/download-source-dataset` after a table address gives the publisher's original file. That is what this skill reads. The
`/download` address gives Figure.NZ's tidied CSV, but it answered HTTP 503 to about three requests in four when checked.

Figure.NZ lists only the current edition of a table and gives each edition a new address. The skill therefore searches
`https://figure.nz/search/?query=…&types=t` for the table's exact title (the years may differ) and publisher, and uses the
edition with the latest year. If the search fails or the title has changed, it uses the address above and warns that it
could not confirm the edition.

## Terms

- Licence: Creative Commons Attribution 4.0 International, declared in each table page's dataset metadata. Credit
  Ministry of Education and Figure.NZ.
- Figure.NZ terms: https://figure.nz/get-involved/our-terms. Original providers must be cited, and the site is to be used
  only for "providing data about New Zealand in an accessible format". Nothing there bars automated access.
- https://figure.nz/robots.txt asks for five seconds between requests. The skill waits that long, also between commands.

## Requests, cache and errors

A first command makes two requests per table: the search and the file. Both are kept for 24 hours in
`$XDG_CACHE_HOME/thecolab-skills/figure-nz` (or `~/.cache/...`) with their original retrieval time, and only once the file has
been read without error. A passing 503 is tried three times.

| Exit | Meaning |
|---:|---|
| 2 | Unknown name, year or option. The message lists what fits. |
| 4 | figure.nz refused or challenged the request |
| 5 | figure.nz did not answer, or answered with a server error |
| 6 | The file is missing or its layout changed. Do not answer from memory. |

## The workbooks

Each has one sheet per characteristic, with headings in row 3, years across and a Total row (none for ethnicity). The student
workbook is the publisher's corrected version. Sheets for affiliation, student type, education region, kaupapa Māori bodies and
equity groups are not used.

When checked, all 2,077 district values in Figure.NZ's CSV of schools matched the workbook. Every sheet of schools, and every
sheet of students but one, adds up to its Total in every year. The exception is students by district from 2019 to 2024: 27 to 156 Auckland students with no local
board are counted both in the Auckland total and in `Not Applicable`. The Auckland total matches the regional sheet.

Figure.NZ's CSV of students answered 503 each time it was tried, so student figures were checked against the sheet totals instead.

The data is flagged as stale 540 days after the newest July, because the 2026 counts came out in November 2026.
