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
The KiwiSaver tag is required. The category can be absent on both cards
and fund pages. Unreadable cards are listed by position and ID when
available. A page with no readable cards fails.
A verified empty search exits 0 and reports that current coverage is unknown. A page outside the result set is an error.

The individual fund page gives dated five-year figures. Use the fund's
accessible chart descriptions and cross-check duplicate summaries. Match
the canonical link and the KiwiSaver tag to avoid ordinary managed funds.
The fee total must agree with the fee summaries. Missing or conflicting
values fail, except when the source explicitly marks the return unavailable.
Only then may its period end also be blank.
Flag periods over 185 days old and reject future periods.

Fixtures use trimmed page structures with synthetic fund details and
amounts. The smoke probe makes one request.
