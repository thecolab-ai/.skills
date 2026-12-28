# Source notes

- Primary owner: Early Settler Australia
- Primary source: https://earlysettler.com.au/
- Data licence: All rights reserved. No open licence identified.
- Declared outbound hosts: earlysettler.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Check visible SKU and title against the JSON-LD Product, and the canonical
URL, display price, price in cents and AUD metadata against its Offer.
Reject redirects. Read regular prices only from the same visible price row.
Leave a malformed regular price unknown even when the listed price verifies.
Keep the Product Details and Technical Details tables separate from the
dimension count. Omit the comfort scale endpoints, which label the scale.
A missing value skips that row. An unreadable optional details table counts
as one omission. Missing main dimension labels, conflicting dimensions or
inconsistent carton numbers fail verification even on blank carton rows.
The dimensions tab may contain numbered cartons without a declared total.
The optional assembly details block is separate from generic assembly text.
No source refresh schedule. Reduced fixture uses a short title, example
handle and observed dimension and price facts. Trading terms at
https://earlysettler.com.au/pages/terms-conditions.

Early Settler’s robots.txt restricts collection filters and sorting, outside the product pages used here.
