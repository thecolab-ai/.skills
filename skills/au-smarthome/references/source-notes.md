# Source notes

- Primary owner: SmartHome Australia
- Primary source: https://www.smarthome.com.au/product/
- Data licence: No open licence identified.
- Declared outbound hosts: www.smarthome.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One product page request. Validate canonical link, SKU, currency and displayed price against the product offer. Parse only the variation JSON and labels on that page, without executing scripts or submitting forms. Availability in the parent offer can disagree with individual options. The fixture retains a reduced variable-product structure with illustrative names and identifiers.

When a bundle has a zero base price, require the visible starting price to
match the lowest verified component price. Check each component against
its own displayed price. Report malformed components and options by
identifier, leaving their stock and price unknown. For partial option lists,
check each retained price against the displayed bounds. Only complete
lists can establish both endpoints.
