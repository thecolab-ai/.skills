# Source notes

- Primary owner: ACT Government
- Primary source: https://www.act.gov.au/environment/animals-and-plants/animals/wildlife-management/fish/recreational-fishing-in-the-act
- Data licence: CC BY 4.0 except where noted
- Declared outbound hosts: www.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The [ACT robots.txt](https://www.act.gov.au/robots.txt) sets `Crawl-delay: 20` for general crawlers. Wait at least 20 seconds between requests to www.act.gov.au, including separate runs.

One public GET via nzfetch. No paging or cache. Four tables include a
comparison that overlaps two species. Count each species row once and
the yabby section once. Check headers, counts, section order, key water
notes and the map. The fixture trims the ACT tables, replacing identification
descriptions. See [copyright](https://www.act.gov.au/copyright).

`latest_data` is the guide's last update date. No fixed refresh interval
is given. Flag dates over 365 days old as potentially stale. The guide
has no live closure feed. The ACT uses the Sydney time zone.

Exit 2 for invalid filters, 4 for blocks and rate limits, 5 for unavailable
and 6 for malformed, incomplete or future-dated pages.

Warnings name incomplete or withdrawn species rows. A miss with any
skipped rows, a broken cod comparison or missing shared rules exits 6.
