# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://data.nt.gov.au/dataset/nt-fauna-species-checklist
- Data licence: Creative Commons Attribution
- Declared outbound hosts: data.nt.gov.au, ftp-dlrm.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Follow the single XLSX download linked from the public dataset page.
Read all six animal tabs, preserving blank optional cells by column
reference. Keep the species and subspecies fields separately.
The fixture retains selected cells from the 10 September 2026 workbook
and reconstructs a small workbook for offline checks.

latest_data is the common calendar date in B3 (This update) across
the six sheets, with no time zone supplied. The publication schedule
is unknown. Warn on dates more than two years (730 days) old as a local
freshness guard. Retrieval time is UTC.

Exit 2 covers invalid filters and out-of-range pages, 4 blocked or rate
limited, 5 network failure and 6 changed or incomplete data.

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.

Check the notice for skipped incomplete or repeated checklist rows. Matches can be incomplete.
