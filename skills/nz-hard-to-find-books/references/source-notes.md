# Source notes

- Primary owner: Hard To Find Books Limited
- Primary source: https://www.hardtofind.co.nz/book/advancedsearch
- Data licence: All rights reserved. No open licence identified.
- Declared outbound hosts: www.hardtofind.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the public keyword GET at /book/advancedsearch?q=...&page=N.
Each call reads one page. Respect the ten-second delay between requests
specified in robots.txt. Check the echoed search, printed range and card
count. The catalogue says online listings are updated daily. No individual
update date is given. Treat the publisher line as free text. The paragraph
before the publisher is the seller's description. Quote relevant details
only, as inscriptions may name people. Verify the echoed query against
the exact terms sent. The site distinguishes O'Brien from OBrien.
The default spelling changes can affect results. Use `--literal` for the
original keyword search, which only collapses whitespace.
If a copy ID repeats on a page, skip all listings with that ID to avoid
attributing the wrong description or price to a copy.

The fixture uses the site's card structure with example records, without
descriptions, keywords or images.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.

The empty.html fixture retains the search echo and results area for q=zzqxwv89137&page=1.
