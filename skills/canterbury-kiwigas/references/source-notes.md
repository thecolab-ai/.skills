# Source notes

- Primary owner: KiwiGas
- Primary source: https://kiwigas.co.nz/lpg-gas-refill-islington-christchurch/
- Data licence: © KiwiGas. All rights reserved.
- Declared outbound hosts: kiwigas.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Verify canonical URL and station heading. Read optional hours and address
under that heading, excluding the footer that lists both stations.
Use only the depot tables for prices. Delivery promotions elsewhere on the page show conflicting prices.
No independent price date or update cadence is published for depot prices.

Pair the two columns in order within each list. Keep blank prices in
place. The sale columns have a trailing line break. If column lengths
disagree, skip that list and report the size labels. Totals count size
entries before skips. If a column layout cannot be read, total is null
and unreadable_sections lists the affected tables. A duplicate size, missing marker or invalid price
marks affected entries unknown. The fixture retains trimmed markup with
example amounts.

Bad arguments exit 2, access refusals 4, network failures 5 and changed
structure, missing shared conditions or unreadable data rows throughout 6. Blank columns are unreadable. If neither list yields a price the lookup exits 6.

The site’s robots.txt allows reference use, excludes AI training and disallows GPTBot and other named crawlers.
