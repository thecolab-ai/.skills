# Source notes

- Primary owner: Macpac New Zealand
- Primary source: https://www.macpac.co.nz/search/go
- Data licence: © Macpac New Zealand Limited. No open licence identified.
- Declared outbound hosts: www.macpac.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public keyword grid uses q, start and sz. Count products separately
from article hits. A category redirect can reset the offset. In that case
request the destination grid at the requested offset and verify the current
page. Some grids contain fewer tiles than advertised.

Use the current price inside price-sales and preserve its qualifier.
The standard and previous prices, hidden badge alternatives and promotional
copy are separate. Read only unambiguous NZD amounts in price-standard and
price-was for comparison. On direct grids, check the breadcrumb against the
requested term and report any explicit “Showing results for” correction. No revision timestamp is supplied. The fixture uses
trimmed grid markup and illustrative product values.

A verified zero for the requested search exits 0. Stock availability remains unknown.

The empty fixture retains both echoes of zzqxvzxq. The clearance search redirected to /clearance?search_term=clearance and reset the offset. Keep search_term when requesting the next page.

Macpac redirects “backpacks” to /backpacks-range and “sleeping bags” to
/sleeping-bags with a singular search_term. “Puffer”, “puffer jacket”
and “down jacket”, including plurals, reach /puffer-jackets without a
search_term. For these categories, use the same path and parameters
when restoring the offset. Only a direct search can verify zero matches.
