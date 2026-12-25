# Source notes

- Primary owner: Lifely
- Primary source: https://lifely.com.au/
- Data licence: All rights reserved, no open licence identified.
- Declared outbound hosts: lifely.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Predictive search requests product suggestions by title or variant SKU.
A product lookup reads its public page and Shopify .json record without
caching. Match IDs in the selector, stock label containers and feed. A
generic available flag can include pre-orders. Do not use it as inventory.
Use the store's AUD amount and leave latest_data null. The updated_at
field can change on retrieval. Stock refresh frequency is undocumented.
The store can redirect regional connections to its New Zealand storefront.
An Australian lookup exits 5 when that redirect is reported.

The fixtures reduce the Snuggle Sofa Bed product to two factual variants.
See https://lifely.com.au/pages/terms-of-service sections 14 and 15.

Shop robots.txt disallows automated access to the suggestion search path. Check permission before use.
