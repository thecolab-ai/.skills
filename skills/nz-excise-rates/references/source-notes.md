# Source notes

- Current notices: https://www.customs.govt.nz/about-us/news/important-notices, whose list comes
  from `/api/news/items` with the id in the page's `data-parent-id`.
- Archive: https://www.customs.govt.nz/about-us/news/important-notices-archive, one page a year.
  Customs moves notices there when a new year starts, and their addresses change.
- A notice is found by its title each time: alcohol or tobacco, with rate, excise, levy or
  duty. The current list is searched first, then the archive of this year and the last two.
  With `--year` it is that year's archive and the one before, because January's tobacco rates
  are announced in December. A year not archived yet is skipped.
- The first notice, newest first, with a table whose latest start date fits is used. In 2025
  an "Update on" notice replaced the July alcohol notice, and it is listed first.
- Checked 30 December 2026: all 29 alcohol and tobacco rate notices from 2017 on. Those with
  a table of rates starting from 2020 all read fully. Earlier ones are left out: the 2018 tobacco notice
  puts two rates in one cell and prints the wrong year in its heading.
- Tables: a heading row with "from" and "to" dates, then a rate in each cell. The January 2025
  tobacco table has a second heading row for heated tobacco. Merged cells are filled in.
- The July 2024 cut to heated tobacco duty was announced without a table. Its rates are in
  `tobacco --year 2025`, headed "Temporary Reduced Rates".
- The January 2027 tobacco notice says "from 1 January 2027" in its table and "after midnight
  on 1 January 2027" in its text. The answer notes it.
- The 2020 levy notice prints 0.51112 for class A and the 2021 notice 0.5112. Both are given as
  printed.
- robots.txt (30 December 2026) leaves `/about-us/` and `/api/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/about-us/news/important-notices
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30
