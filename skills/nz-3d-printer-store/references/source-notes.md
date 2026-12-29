# 3D Printer Store

- Authentication: none
- Last verified: 2026-12-27

One or two sequential GETs of https://3dprintingservices.co.nz/wp-json/wc/store/v1/products
with search term, ascending ID, offset and selected public fields.
Request eleven products to detect another page for a single term or numeric SKU.
For multiword queries, request up to 100 products for the longest word
or SKU component. Verify that term against the title or SKU, then filter
and page locally. A full batch may omit matches. In that case request
the original phrase instead, with the selected page offset, and mark
the response partial even on an empty first page.
`meta.query` retains the full term. Only read variation attributes from
variable products. Simple listings can retain obsolete variation values.
No cache or dated price
history. The JSON uses NZD cents. Verify two minor units and the +gst
suffix. Empty stock text can accompany an explicit stock class. Check
the class against backorder and stock booleans. Check positive NZD cents, a matching minimum and ordered bounds for
variable prices. Skip unverified products by ID or absolute position.
Use the raw count for paging even when the eleventh ID is missing.
Fail if no verifiable products remain or known IDs are out of order. The fixture trims a store response and substitutes
illustrative product details. No open licence identified at
https://3dprintingservices.co.nz/shop/.

A verified response listing no products succeeds with empty results. Pages past the end exit 2.
