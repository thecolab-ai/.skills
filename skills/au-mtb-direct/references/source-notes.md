# Source notes

- Primary owner: MTB Direct Australia
- Primary source: https://www.mtbdirect.com.au/
- Data licence: Website terms, no open licence identified
- Declared outbound hosts: www.mtbdirect.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read /search/suggest.json for discovery, including the store's price_min
and price_max in dollars and boolean available flag. Discard tracking parameters.
Read Product JSON-LD in /products/{handle} and require the requested URL.
Family pages can have a dummy zero-price Shopify record. Instead use the
page offers in AUD and compare with the option grid by SKU when present.
Read selected literal fields including pdpgriddata without executing page code.
For a single offer on its own page, use the product title link and adjacent
option list when there is no grid. A grid can omit
sold-out variants. Preserve their offers with a family-name warning. Mark
grid count discrepancies partial. Do not follow links automatically.
No refresh interval known. No paging on the offer list.

Fixture contains two trimmed listings and two offers with grid fields,
without descriptions or images. Run scripts/test_contract.py offline and
scripts/smoke_test.py for live checks.

An empty suggestion list succeeds (exit 0). It leaves catalogue coverage unknown.
