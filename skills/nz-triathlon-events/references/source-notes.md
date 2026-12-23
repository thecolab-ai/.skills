# Source notes

- Primary owner: Triathlon New Zealand
- Primary source: https://www.triathlon.kiwi/events-calendar
- Data licence: All rights reserved
- Declared outbound hosts: www.triathlon.kiwi, docs.google.com, doc-0c-7s-sheets.googleusercontent.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Check the calendar widget still references the pinned published Google Sheets
CSV before fetching it. Its redirect host is allowlisted explicitly. Changes
require re-verification. The widget specifies DD/MM/YYYY with a blank end for
one-day events. It retains past dates for search. The CLI sorts all rows by
start date. Website fields without an absolute HTTP(S) link return null.
The fixture retains three listings with descriptions, organisers and images
removed. No update schedule is stated. The CSV has no published total to
check for omissions at a row boundary. Blocked requests exit 4, unavailable
sources 5, malformed or empty exports 6.
