# Source notes

- Primary owner: Queen Victoria Market Pty Ltd
- Primary source: https://qvm.com.au/meet-our-traders/
- Data licence: © Queen Victoria Market, all rights reserved
- Declared outbound hosts: qvm.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read sitemap_index.xml, then its single trader-sitemap.xml. Compare the
last modification with the directory root and newest trader when present. Exclude the
root. The publisher gives no independent stall total. Category pages can
require Load More, so they are not used to enumerate traders.

When no URL matches a query of at least three words, check titles only
if one to three IDs start with the first two normalised words. Read these
profiles sequentially and require the complete query in the normalised title.
Results include the same location fields as a stall lookup. Malformed or
duplicate entries are excluded and counted. A partial index cannot verify a miss.

For a selected URL verify the canonical link, match article modification
time when supplied and read the map marker in the trader info list.
Some pages have a street address only, differing weekday lines or no
location. The market-wide holiday header and map day links do not establish
trading days. No contact, order or account data is returned.

The fixture uses the site's markup with synthetic trader and stall details
because there is no open licence. Offline tests cover missing markers,
split and inconsistent sitemaps and network failures. The live smoke test
reads the index and checks coffee matches. Blocked requests exit 4,
transport failures 5 and changed pages 6.
