# Source notes

- Owner: Ministry of Social Development, Guide to Social Development Policy (MAP) deskfile.
- Contents: https://map.workandincome.govt.nz/map/deskfile/extra-help-information/special-needs-grant-tables/index.html
- Authentication: none. Plain GET, server-rendered HTML.
- Licence: CC BY 4.0 with stated exclusions such as logos and third-party material.
- Robots: map.workandincome.govt.nz/robots.txt redirects to the Work and Income file, which
  sets no limits for general agents.
- Last verified: 2026-12-30. All 8 current tables and more than 110 earlier pages were fetched and
  parsed. On each dated page, the date in the title matched the date in the text.

## How it reads them

- Each current page states the day it applies from and links to earlier tables named "At 1 April
  2025". The skill takes the newest one on or before the day asked for.
- The current page's own list is used because the chapter contents page misses the 26 November
  2018 emergency table and points its "At 1 July 2021" rural entry at the current page.
- Income and asset tables before April 2005 sit in another chapter and are not read.
- The benefit transfer table has no date.
- The first table row is the header, in ordinary cells. Merged cells are repeated into each row
  they cover, so "Food" and "Driver Licence" stay with every row under them.
- Status wording varies in the source: "non-recoverable", "non recoverable" and "non-recoverable
  or recoverable".
- One stand-down row, for couples with children, prints the "single, 20 to 24 years" Jobseeker
  rate as its maximum. That is the source's wording.

`scripts/mapguide.py` reads pages, `scripts/schedules.py` picks dates and reads tables,
`scripts/kit.py` handles errors and output and `scripts/offline.py` serves saved pages to the
tests. Fixtures are trimmed copies of real pages.
