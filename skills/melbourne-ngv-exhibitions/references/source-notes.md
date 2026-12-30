# Source notes

- Primary owner: National Gallery of Victoria
- Primary source: https://www.ngv.vic.gov.au/whats-on/exhibitions/
- Data licence: NGV copyright restrictions apply, see below
- Declared outbound hosts: www.ngv.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET for the current and upcoming section. NGV sets no visible
refresh schedule. Check the grid's links and pagination before filtering.
The page has no separate total. Skip ambiguous repeated links, stale dates
and malformed cards individually. Require at least one verifiable dated
card to establish that the programme is current. Read visible dates because the
hidden filter dates can exclude the last day. A missing start year takes
the closing year in abbreviated ranges. Two-digit years are read with %y.

See [NGV copyright](https://www.ngv.vic.gov.au/about/reports-and-documents/copyright-and-reproductions/).
Exit 2 indicates unknown or unmatched filters, 4 blocked or rate limited,
5 unavailable and 6 changed or stale data.
