# Source notes

- Primary owner: Discount Office
- Primary source: https://discountoffice.co.nz/
- Data licence: Copyright Adamco Limited. No open licence identified.
- Declared outbound hosts: discountoffice.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for predictive suggestions at `/search/suggest.json` or
for an individual `/products/{handle}` page. Read the primary product
pricing block before the form, excluding tables for related products.
Use printed cell text because both data attributes can contain the
inclusive amount. Check the first and last prices against the display,
quantity ranges for continuity, and the SKU, title, currency and main
price against the structured offer. An unreadable intermediate price
pair is skipped only when the quantity ranges and both endpoint prices
still verify. For a ProductGroup, require one
variant matching the displayed SKU, its parent title and the exact
product path with a numeric variant parameter. Use the displayed product's
13-digit identifier where supplied. Brand can come from its parent group.

No source refresh schedule stated. The fixture retains the relevant
source structure with illustrative products and amounts. Credit the
retailer and link to the current product page.
