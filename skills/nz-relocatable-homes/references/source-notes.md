# Source notes

- Primary owner: Waikato Building Relocators
- Primary source: https://www.waikatobr.co.nz/buy-a-home/
- Data licence: No open licence found. Check permission for reuse.
- Declared outbound hosts: www.waikatobr.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET. Bound the cards between the current homes and buying process
headings. Reconcile titles, price labels, property details and button URLs.
Report skipped cards by number and title. Keep one copy of identical
listings. If cards for the same URL disagree, skip all conflicting copies
before applying the room, title and price filters.
The final sold-homes photo caption is outside the inventory. No independent
total, publication date or update cadence. Treat completeness as page only.
The [FAQ on the stock page](https://www.waikatobr.co.nz/buy-a-home/) describes
the separate quote. No use of third-party endpoints.

Fixture keeps two trimmed cards and a shortened example quote. No licence
found in the [sitemap](https://www.waikatobr.co.nz/sitemap.xml). Fail with
2 for invalid filters, 4 blocked or limited, 5 unavailable or 6 for changed
or missing source data. JSON errors have empty results.

A stock section with no home cards exits 6. Availability remains unknown.
