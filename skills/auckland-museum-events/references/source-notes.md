# Source notes

- Primary owner: Auckland Museum Trust Board
- Primary source: https://www.aucklandmuseum.com/visit/whats-on
- Data licence: No general reuse permission
- Declared outbound hosts: www.aucklandmuseum.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the default weekly page only. No query routes, ticket pages or booking
actions. The fixture retains two factual card records from the 23 December
2026 page, with classes and markup shortened and the count adjusted.
It excludes images, descriptions and other creative material.

The displayed date range must include today in Auckland. The update
schedule is unknown. A truncated page, missing subtitle structure or
inconsistent count fails with exit 6. A lower shown count than total is
partial. Exit 2 means invalid input or no visible match, 4 blocked or
rate limited and 5 unavailable. JSON uses error_envelope on failure.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
