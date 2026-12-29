# Source notes

- Primary owner: Tasmania Parks and Wildlife Service
- Primary source: https://parks.tas.gov.au/explore-our-parks/know-before-you-go/park-passes-and-entry-fees
- Data licence: Tasmanian Government copyright, non-commercial with attribution
- Declared outbound hosts: parks.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the six tables and neighbouring conditions in one GET. Preserve
decimal currency strings, remove zero-width spaces and keep general and
concession prices separate even where both occur in one cell. Reject
changed headings, row counts, incomplete cells or missing concessions.
Last modified is day/month/year and assumed Australia/Hobart with
daylight saving. The page notes annual CPI reviews. Reject page revisions
in the future and warn on revisions older than 400 days. A recent page edit cannot guarantee
every fee is current.

The fixture uses the table layout with synthetic labels and amounts,
without bundled fee data. See [Tasmanian Government copyright](https://www.tas.gov.au/codi).

Tasmania Parks’ robots.txt excludes Meta-ExternalAgent and disallows crawling /search.
