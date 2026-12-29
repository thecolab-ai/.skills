# Source notes

- Primary owner: Hamilton City Council
- Primary source: https://www.hamiltonpools.co.nz/waitaigym
- Data licence: © Hamilton City Council. All rights reserved.
- Declared outbound hosts: www.hamiltonpools.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET. Check the canonical URL, both timetable sections and their
weekday headers. Read each labelled span separately and join pool colours
to the legend and class names to the duration headings. For Reformer Pilates read the mode-specific
durations and unstaffed qualifier from the description under the heading. Ignore membership
pricing tables and external booking links. No independent session total,
revision date or update frequency is published. A changed table structure
or a table with only malformed entries fails the request. The fixture retains
trimmed page markup with synthetic sessions and pool names.

[Robots](https://www.hamiltonpools.co.nz/robots.txt) allows the public path.
The [conditions of entry](https://www.hamiltonpools.co.nz/tandcs) give no
reuse licence. A cloud request returned HTTP 403 while the page was available
on a New Zealand home connection.

A day with no matches on a complete timetable exits 0. If one intact table
is blank, matches from the other table carry a partial warning. Report the
affected class group. Two intact blank tables return no listed classes.
Broken layouts and searches where skipped entries could hide the only match exit 6.

The trimmed sunday.html preserves both weekday headers and one time row
from each live table on 26 December 2026. Neither table listed Sunday.
