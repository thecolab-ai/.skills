# Source notes

- Primary owner: NZ Timber
- Primary source: https://www.nztimber.net.nz/shop
- Data licence: NZ Timber. No open reuse licence identified.
- Declared outbound hosts: www.nztimber.net.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read of /shop. The [robots file](https://www.nztimber.net.nz/robots.txt)
disallows format=json. This CLI reads the visible HTML listing instead.
Check unique links, card counts, titles, status flags, price cells and footer.
Isolate malformed cards and skip both copies of a repeated link. The
`skipped` list gives positions, readable titles and reasons. A miss in a
partial shop fails verification.
There is no independent visible total or update time. A complete card
removed by the publisher cannot be detected. No stock or unit conversions.
The fixture retains five trimmed card structures with sample identifiers
and paths. No images, descriptions or checkout data.

Run scripts/test_contract.py offline and scripts/smoke_test.py for live
verification. A blank grid fails verification. Exit 2 for invalid input or a miss in a populated shop, 4 blocked, 5 unavailable,
6 changed, incomplete or paged shop.
