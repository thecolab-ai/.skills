# Life Pharmacy NZ source notes

- Authentication: none
- Last verified: 2026-12-23

[Life Pharmacy NZ](https://www.lifepharmacy.co.nz/) publishes product
details under `/products/{handle}?country=NZ`. Check the canonical URL,
active currency, initial SKU, title and both the main and floating prices
against their cent attributes. Reject inconsistent prices. Read neither
instalments nor offers from product recommendations as the product price.

The secondary JSON-LD comparison requires one NZD offer for the same
product and SKU. A bare 12-digit GTIN starting with zero can make the
JSON invalid. Quote just that identifier before decoding. Other failures
of the comparison leave the displayed price and a partial warning.
There is one page per lookup, no promised refresh schedule and no cache.

[Terms](https://www.lifepharmacy.co.nz/pages/terms-and-conditions) restrict
use to personal, non-commercial purposes without written consent. The price fixture
stores two SKU and numeric price observations with synthetic test markup.
The trimmed `missing-product.json` records the 26 December 2026 HTTP 404
with its original product URL, NZ country parameter and store error page.
A generic 404 cannot establish that the handle is missing. [Robots](https://www.lifepharmacy.co.nz/robots.txt)
restricts recommendation and filtered links. The lookup uses neither.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live page. JSON envelopes use `scripts/provenance.py`.

Life Pharmacy’s robots.txt excludes sorted and combined collection filters, which this lookup avoids.
