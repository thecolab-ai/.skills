# Source notes

- Primary owner: Wildfire Sports & Trek
- Primary source: https://www.wildfiresports.com.au/gear/camping/
- Data licence: No open licence identified
- Declared outbound hosts: www.wildfiresports.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use one category GET and at most one linked product GET. The first page has no
query. Later pages use `?pgnum=N`. Beyond the last page the retailer shows
an empty category message with no cards or total. Verify the canonical category
URL before reporting invalid input. Check the current link, all page numbers and
card count against Products Found. Item links must be on the listing. The card
can show only the first 76 characters. Check that prefix against the link
title before returning the full name. Compare typography loosely, keeping
negative temperature signs. Return a FROM amount only when the printed
dollars match the card’s conversion amount. Match the canonical URL, heading and
JSON-LD SKU against the visible SKU. Read the specifications panel, omitting
barcode and internal location fields. A ProductGroup can cover several offers.

The price must match the page's AUD amount and have an unexpired
`priceValidUntil`. Check the date inclusively against Australia/Brisbane
(the retailer's local day, UTC+10). The site gives no time of day or
update cadence. Omit `latest_data` because expiry does not date the data.

[Terms](https://www.wildfiresports.com.au/terms_of_use) restrict reproduction.
Fixtures use trimmed markup patterns, substituted product identifiers and
sample values. No product descriptions or images are bundled.

Wildfire’s robots.txt asks for at least one second between requests, including separate runs.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.

The empty fixture is trimmed from Sleeping Mats at `?pgnum=20`. Its canonical URL points to the category even though the requested page is past the end.
