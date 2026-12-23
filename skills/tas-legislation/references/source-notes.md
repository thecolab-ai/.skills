# Source notes

- Primary owner: Tasmanian Government
- Primary source: https://www.legislation.tas.gov.au/
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.legislation.tas.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The homepage links /feed?id=act-year and /feed?id=sr-year. Each has
one Atom document, no archive count and a feed timestamp that changes
between requests. The newest publication may be much older. No update
schedule is assumed. The CLI warns after 90 days without a publication.

The published date must match the entry's update date. The in-force
version in the link can predate or follow publication. Feed timestamps
more than two calendar days old or in the future, entries outside the
annual window, empty feeds, pagination, duplicate IDs and malformed
XML fail with code 6. Blocks return 4 and network errors return 5.

Fixtures keep selected entries from both feeds.
© The State of Tasmania (The Department of Premier and Cabinet).
Based on material from the Tasmanian Legislation website at 23 December 2026.
For the latest information on Tasmanian Government legislation please go to
www.legislation.tas.gov.au.
