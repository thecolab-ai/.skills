# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://www.dia.govt.nz/Official-Information-Act-Requests-2
- Declared outbound hosts: www.dia.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| List | Address | Shape |
|---|---|---|
| OIA responses | https://www.dia.govt.nz/Official-Information-Act-Requests-2 | one table: Refno, OIA decision date, Request detail, Link to response |
| Releases and briefing titles | https://www.dia.govt.nz/Proactive-Releases | `h2` areas, `h3` sections, a Date/Title table in each |

Each page holds its whole list (about 630 KB) with no paging. On 2026-12-30 they held 1,310 OIA rows,
433 releases and 2,681 briefing titles.

## Layout facts the parser relies on

- OIA rows are not in date order. Dates are day/month/year. Two dates in one cell mean two decisions;
  the later is used. Ten rows had an impossible or partial date and one had no link.
- References appear as `2526-0568`, `21/22-0418`, `2425 0735`, or two in one cell. `ref` compares digits,
  also against the file labels.
- One link can be split over several `<a>` elements. These are joined. Unlabelled links are not shown on
  the page and are left out. File addresses are given as published, including misspelt ones.
- Briefing headings hold a period ("11 January to 10 April 2023"). A few month names are misspelt and are
  read by close match. A heading that still gives no period leaves the dates null.
- A briefing table's own heading names the portfolio. "CVS" and "Community Voluntary Services" are
  reported as Community and Voluntary Sector. The October 2021 lists name none.
- The Phillips inquiry release is a list, not a table, and has no date.

## Terms checked

https://www.dia.govt.nz/Copyright (CC BY 4.0, written attribution, accurate reproduction) and
https://www.dia.govt.nz/Terms-of-use (no warranty of continued service). robots.txt disallows `/*.pdf`,
`/search` and some licensing databases. No PDF is fetched.

Fixtures are trimmed copies of both pages with rows about departmental topics only.
