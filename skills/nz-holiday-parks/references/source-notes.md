# Source notes

- Primary owner: Holiday Parks New Zealand
- Primary source: https://holidayparks.co.nz/find-a-holiday-park/
- Data licence: Holiday Parks New Zealand copyright, no open licence identified
- Declared outbound hosts: holidayparks.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Check https://holidayparks.co.nz/sitemap_index.xml for exactly one operator
sitemap. Last modification comes from each URL's lastmod or the individual
page's article:modified_time. Listings can be refreshed together, so these
dates do not establish when the operator checked any price or facility.

The parser checks the canonical park link and reads the visible operator
heading, address, optional Open Hours, price label and Park Features list. It does not load the
booking widget. The XML fixture contains two public links and timestamps.
The HTML fixtures use invented details in the observed structures. The
features panel is optional. Its heading, navigation link or wrapper without
a readable list is a format error.
