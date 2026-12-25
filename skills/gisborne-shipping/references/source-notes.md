# Source notes

- Primary owner: Eastland Port
- Primary source: https://eastlandport.nz/operations/shipping-schedule
- Data licence: © Eastland Port. All rights reserved.
- Declared outbound hosts: eastlandport.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page via nzfetch. Respect the ten-second robots.txt crawl delay between calls. The page has a
single update stamp and multiple tables. Include rows hidden by Show all
vessels. Ignore nested detail tables that repeat the vessel and use different
field layouts. Validate each selected board's own headings and dates. Require
a vessel name. Missing or unreadable times are null with a vessel and column warning. Reject a board with no readable times.
Reject exact duplicate rows. Distinct visits by one vessel are normal.

The port does not publish an independent total. total counts the selected
table's parsed rows and returned counts matches. paging_complete covers that
HTML table only. partial is always true. latest_data is the schedule's own
update label. Resolve Today and Yesterday against the in-port heading,
which can lag the NZ calendar after midnight. Flag dates that differ from the current NZ day, including an
absent in-port date. This is a conservative warning. No refresh interval is
assumed. The port's footer reserves rights. Fixtures trim the markup to a
few ship and timetable facts and are not a current reference.

Exit 2 indicates invalid arguments or no matching name, 4 blocked or limited
access, 5 network failure and 6 changed, incomplete or missing content. A board with headings and no vessels also exits 6: the port prints no notice, so it looks the same as a schedule that failed to load.
