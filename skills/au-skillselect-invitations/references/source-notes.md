# Source notes

- Primary owner: Australian Government Department of Home Affairs
- Primary source: https://immi.homeaffairs.gov.au/visas/working-in-australia/skillselect/rounds/invitation-rounds
- Data licence: CC BY 3.0 Australia for covered material
- Declared outbound hosts: immi.homeaffairs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page renders its tabs from an HTML-encoded JSON value. Use the
current round tab only. Its invitation heading and introductory sentence
give the date. Internal HTML IDs can refer to unrelated earlier dates.
Dates are calendar days, with Australia/Sydney used for the future check.
The page supplies no independent occupation count. The two tables precede
a separate program-year breakdown. A changed subclass mix or changed
headings fail the entire query. Tie breaks are day/month/year.

Exit 2 covers invalid filters and no matching row, 3 missing time zone
data, 4 blocked or rate-limited access, 5 network failures and 6 changed
or incomplete tables. Retry-After is retained in JSON when available.

The fixture trims the 15 October 2026 round to seven rows including
a repeated label and problematic dates. Source and attribution as above.
