# Source notes

- Primary owner: CartridgesDirect
- Primary source: https://cartridgesdirect.com.au/
- Data licence: Personal use only. Copyright reserved.
- Declared outbound hosts: cartridgesdirect.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read search.php without session state and discard tracking parameters.
Validate product-only counts against the selected page size, current page,
links and grid. The hidden News & Information tab can paginate separately.
The headline can include editorial content. Recommendations
follow the bulk order footer and are excluded. Search prices come from
the product price with tax in each card. Ignore savings and RRP. When the
product page publishes both tax-inclusive and tax-exclusive metadata, use
the single AUD amount matching the displayed tax-inclusive price before
the Quick facts SKU. Keep the two SKU fields
distinct. The Details SKU is optional on bundles. Quick facts SKU and
product type remain required.
The reduced fixtures use public prices and product identifiers with a
shortened final page and synthetic description text.
See https://cartridgesdirect.com.au/copyright for restrictions.

Robots.txt asks for ten seconds between requests.
