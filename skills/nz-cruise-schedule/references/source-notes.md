# Source notes

- Primary owner: New Zealand Cruise Association
- Primary source: https://newzealandcruiseassociation.com/schedules/
- Data licence: Copyright New Zealand Cruise Association. No open licence identified.
- Declared outbound hosts: newzealandcruiseassociation.com, docs.google.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Three sequential public reads. The schedule page references its schedule
script. Read that script as text to locate the published 2026–27 Google
sheet. Never execute it. Accept only the public sheet path. The default
website view can hide past rows. This lookup uses the full season sheet.

The sheet splits rows over several HTML tables. Read every table with
one shared heading, check continuous sheet row numbers and compare each
weekday with the calendar date. Report isolated unreadable cells and
incorrect row widths by row number. Leave the skipped ship and port blank
when their columns cannot be identified. Missing row numbers and changed
headings still invalidate the sheet. Date filters use printed dates only,
including rows with overnight markers. No independent total or update timestamp
is published. Warn on an expired schedule after the last departure date
using the Pacific/Auckland calendar. The source does not label the clock
zone for individual calls.

Exit 2 indicates invalid or unmatched input, 4 access refused or rate
limited, 5 network failure and 6 changed or incomplete data.
The fixture uses the sheet's trimmed table layout with synthetic calls.
