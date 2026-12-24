# Source notes

- Primary owner: University Book Shop Otago
- Primary source: https://www.unibooks.co.nz/
- Data licence: No open licence identified.
- Declared outbound hosts: www.unibooks.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use OpenCart's product/search route with search and page only, then
product/product with the chosen product_id. Search uses the default 15
results per page. Check the echoed search heading and footer range.
The footer total can disagree with the actual number of cards, so keep
both counts. Discard unverifiable prices and duplicate product IDs.
Read the selected product ID, ISBN, availability label and NZD price
from the detail page. No update schedule is stated.

Fixtures trim the public HTML to the listing fields, with substituted
names, IDs and ISBN. No images, reviews or descriptions included.
