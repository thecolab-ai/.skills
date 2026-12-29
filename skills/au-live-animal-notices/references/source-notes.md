# Source notes

- Primary owner: Department of Agriculture, Fisheries and Forestry
- Primary source: https://www.agriculture.gov.au/biosecurity-trade/export/controlled-goods/live-animals/advisory-notices
- Data licence: CC BY 4.0 with exceptions. https://www.agriculture.gov.au/about/copyright
- Declared outbound hosts: www.agriculture.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27


One GET reads all three unpaged advisory tables, including the two
collapsible sections. No separate total is published. Counts cover
the rows on this page before filtering. The numbers have gaps. The
older regulatory section is a separate list, not a complete archive.
By default only the index is fetched. With `--details`, one additional
GET reads the verified notice URL for the selected number. Check the
heading, opening date and any index date. Read only the first paragraph
directly under Purpose, returning null if unavailable or potentially hidden.
If the detail request fails, `meta.detail_url` identifies the requested
notice and `meta.returned` is zero. No attachments
are fetched and legal effect is unknown.

The page update has an explicit UTC offset checked against Australia/Sydney
including daylight saving. Notice dates are calendar dates. Updates over
90 days old trigger a caution. Damaged rows and duplicate notice numbers
are withheld by section, position and number where readable. Either an old
page or skipped records sets `partial`. A changed table, missing update
or no verifiable rows fails the lookup.

Exit 2 covers invalid input or no match in a populated list, 3 missing time zone data, 4 blocked
access, 5 network failures and 6 changed or unverifiable data. The fixture
keeps four DAFF rows with link metadata removed under the licence in SKILL.md.

If a filter finds no match and any records were skipped, the command exits 6.
An advisory section without rows exits 6. Export conditions remain unknown.
