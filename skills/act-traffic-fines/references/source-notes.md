# Source notes

- Source: https://www.data.act.gov.au/d/vr9h-djj8
- Authentication: none
- Last verified: 2026-12-23

[ACT Government metadata](https://www.data.act.gov.au/api/views/vr9h-djj8) describes daily traffic and camera records from July 2021.
The CLI checks global offence date bounds, then fetches filtered totals and a breakdown by original type and description from Socrata.
Its three request URLs appear in JSON. It strips display padding after grouping.
The fixture contains these three responses for NSW registrations on 1 November 2026.

The CLI requests one group beyond the 1,000 group cap and checks counts, dates and amounts against the independent aggregate.
Unknown amounts, skipped groups, a month outside full coverage or a latest offence over 45 days old trigger a partial warning.
The 45-day threshold is a local freshness check. Skipped groups have source positions and reasons.
Total and returned counts refer to groups before and after text filtering. Retrieval time is UTC.

Invalid inputs, periods outside published coverage and an offence text matching none of the returned groups exit 2. When the source itself verifies zero records for the period, camera and state, or in its whole table, the CLI exits 0 with no results and a note that coverage may be incomplete. A missing time zone exits 3, blocked or rate limited 4, network failure 5 and unverifiable totals or format 6.

The ACT data portal’s robots.txt asks for one second between requests.
