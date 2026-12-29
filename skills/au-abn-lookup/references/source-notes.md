# Source notes

- Primary owner: Australian Government ABN Lookup
- Primary source: https://abr.business.gov.au/
- Data licence: No explicit reuse licence identified
- Declared outbound hosts: abr.business.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The CLI reads the unique ABN details table from the current details page
and checks its heading against the requested number. Only active and
cancelled status phrases, registration from a date and explicit current GST
non-registration are recognised. Other phrasing, omitted fields, duplicate
tables and missing date footers cause a schema error. Allow one day ahead of UTC for Australian time zones and warn on extractions over a day old.

The fixture keeps the five public factual fields and dates for a corporate
record in reduced HTML. Navigation, page text, links and styling are omitted.

The ABN not found page must repeat the requested number in its no-record notice. That response exits 0 and leaves registration unknown.

The optional Business name(s) table has Business name and From columns.
Dates are returned as `from_date` in YYYY-MM-DD. Number skipped entries
from one after the headings. A changed header, unclosed table, next-page link
or wholly unreadable table is a schema error when names are requested.
The separate Trading name(s) table ceased being updated
in May 2012.

ABR robots.txt permits reference searches, excludes AI training and blocks named crawlers including GPTBot, ClaudeBot and CCBot.
