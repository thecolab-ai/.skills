# Northport source notes

[Northport Ltd](https://northport.co.nz/inportpage/allshippingmovements)
publishes the All Harbour Vessels schedule. Last verified: 2026-12-23

Authentication: none

The tables contain all rows in the HTML. The 25-row page size controls
browser display. Read both full tables before filtering, including any
rows beyond 25. Reject unexpected paging, a missing section, new columns,
duplicate calls or mismatches between the visible times and datetime
attributes. Two leading columns are blank. ETA and ETD are required.
The fixture uses trimmed table markup with substitute vessel data.

Freshness and update cadence are unknown. The CLI rejects schedules
whose last ETD date precedes the UTC retrieval date. It flags selected
departures dated more than one calendar day before that date. These
are coarse checks given the time zone uncertainty described in SKILL.md.
No local caching.

Exit 2 indicates invalid input or no match, 4 blocked or rate limited, 5
network failure and 6 changed, inconsistent or expired schedule.
