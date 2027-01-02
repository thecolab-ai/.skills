# Source notes

- Owner: Ministry of Social Development, Guide to Social Development Policy (MAP) deskfile.
- Contents: https://map.workandincome.govt.nz/map/deskfile/extra-help-information/residential-care-subsidy-tables/index.html
- Authentication: none. Plain GET, server-rendered HTML.
- Licence: CC BY 4.0 with stated exclusions such as logos and third-party material.
- Robots: map.workandincome.govt.nz/robots.txt redirects to the Work and Income file, which
  sets no limits for general agents.
- Last verified: 2026-12-30. Every current and earlier page of the four tables was fetched and
  parsed. On each, the date in the title matched the date in the text.

## How it reads them

- Each current page states "at 1 July 2026" or "From 1 July 2026" and links to earlier tables
  named "At 1 July 2025". The skill takes the newest one on or before the day asked for.
- The current page's own list is used because the chapter contents page misses one
  (gifting at 1 July 2023). A link that leads to a page for another date is refused.
- The first table row is the header, in ordinary cells. Merged cells are repeated into each row
  they cover, so the second "one partner in care" row keeps its category.
- Tables before July 2006 use "Client with a partner" without splitting where the partner lives.
- Older allowance tables have fewer gross columns, so read `measure` for each year.
- The chapter also has weekly maximum contributions by council area. `nz-rest-home-rates` covers those.

`scripts/mapguide.py` reads pages, `scripts/schedules.py` picks dates and reads tables,
`scripts/kit.py` handles errors and output and `scripts/offline.py` serves saved pages to the
tests. Fixtures are trimmed copies of real pages.
