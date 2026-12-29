# Source notes

- Primary owner: Bay of Plenty Regional Council Toi Moana
- Primary source: https://www.baybus.co.nz/fares-and-bee-card/fares/tauranga-and-western-bay-fares
- Data licence: © Bay of Plenty Regional Council Toi Moana. Personal, informational and non-commercial use only.
- Declared outbound hosts: www.baybus.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page per request via nzfetch. Other regional pages are
[Rotorua](https://www.baybus.co.nz/fares-and-bee-card/fares/rotorua-fares)
and [Eastern Bay](https://www.baybus.co.nz/fares-and-bee-card/fares/eastern-bay-fares).
The council terms linked in SKILL.md apply. The test file trims the Waihī panel
to structural labels and price facts. It is not a fare reference.

The pages expose all accordion items without paging. Validate all service and
passenger headings, table counts, matrix sizes, payment headings and prices
before filtering. The Pōtaka matrix has two heading rows and columns. Keep
the source's order and asymmetries. The July comparisons are identified by
both column labels and only excluded alongside matching single-price services.
The 2027 transition notice is required. Recheck coverage when it changes.

JSON meta.total counts included passenger panels before filters. returned is
the matching count. paging_complete covers that page only. partial is always
true because coverage excludes comparisons and validity cannot be verified.
No update schedule or effective date is stated. effective_date is null,
latest_data is omitted and retrieved_at is UTC. No cache.

Exit 2 indicates invalid arguments or no published match, 4 blocked access or
rate limiting, 5 network failure and 6 a missing page or changed schema.
