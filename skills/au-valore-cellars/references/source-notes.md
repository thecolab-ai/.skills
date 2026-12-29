# Source notes

- Primary owner: Ultimax Corporation Pty Ltd trading as Valore Cellars
- Primary source: https://valorecellars.com.au/wp-json/wc/store/v1/products
- Data licence: Copyright Valore Cellars, all rights reserved
- Declared outbound hosts: valorecellars.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public WooCommerce Store API accepts search or sku and returns WordPress
_envelope headers for totals and navigation. Check the returned SKU exactly,
the page length, links and ascending IDs. Only simple, single-price listings
with whole AUD cents and explicit stock and sale flags are supported.
Verified empty searches exit 0. Bad inputs or pages beyond the end give exit 2, access limits 4, network errors 5 and changed
response shapes 6. There is no source-stated price date or refresh interval.

On 23 December 2026 the Coopers Dark Ale six-pack, Coopers Stout 24-pack and
Schweppes Tonic Water 1.1L product pages matched the API prices. The tonic
listing showed out of stock. Fixture values are illustrative in the trimmed
response structure. See https://valorecellars.com.au/terms-and-conditions/
for sale restrictions and the distinction between online and store pricing.
