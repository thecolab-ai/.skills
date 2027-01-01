# Chook Manor source notes

- Authentication: none
- Last verified: 2026-12-27

[Chook Manor Ltd](https://chookmanor.co.nz) publishes a public Shopify feed
under each collection at `products.json?limit=100&page=1`. Verify NZD and
the collection total on the HTML page, then read the required pages in
order. Missing pages or repeated product identities invalidate coverage.
At most 1,000 products are supported per collection. A list of 100 or more
options on one product is treated as potentially capped.

Variant timestamps track the feed request. Product update dates are
unknown, so `updated_at` and `meta.latest_data` are null. No update schedule is promised. A zero price becomes
unknown. The optional compare-at figure is shown only when both prices
are valid and the comparison exceeds the current price. Prices exclude
any additional delivery charges.

Queries fold accents, quotes and dashes for matching and keep hyphenated
SKU fragments together, including codes such as `MDF-400G` that resemble
pack sizes. Pack matching recognises g, kg, ml (including the store's
`mls` spelling) and litres without conversion. Description fallback checks whole words in the same
feed and leaves the original product and option labels intact.

[Terms](https://chookmanor.co.nz/pages/terms-conditions) cover sales,
payment and liability. No open data licence was found. The offline sample
keeps only product identifiers, option labels, timestamps, prices and
online flags from the [drinker listing](https://chookmanor.co.nz/products/metal-poultry-drinker).
No descriptions or images are included.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live collection. The CLI uses `scripts/provenance.py` for JSON envelopes.

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.

A zero collection count and matching empty feed exit 0. Stock remains unknown. Missing pages or conflicting counts exit 6.
