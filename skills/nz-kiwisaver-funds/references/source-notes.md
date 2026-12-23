# Source notes

- Primary owner: Office of the Retirement Commissioner (Sorted Smart Investor)
- Primary source: https://www.smartinvestor.sorted.org.nz/kiwisaver-and-managed-funds/
- Data licence: © Office of the Retirement Commissioner. Source permissions apply.
- Declared outbound hosts: www.smartinvestor.sorted.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public search page supplies the get_results/ endpoint. Its JSON
carries HTML cards. Search extracts identities and categories only.
The CLI checks row counts, next and previous pages, identifiers and tags.
No match or a page outside the result set is an error.

The individual fund page gives dated five-year figures. Use the fund's
accessible chart descriptions and cross-check duplicate summaries. Match
the canonical link and the KiwiSaver tag to avoid ordinary managed funds.
The fee total must agree with the fee summaries. Missing or conflicting
values fail, except when the source explicitly marks the return unavailable.
Periods over 185 days old or in the future fail as a freshness safeguard.

Fixtures use trimmed page structures with synthetic fund details and
amounts. The smoke probe makes one request.
