# Chook Manor source notes

- Authentication: none
- Last verified: 2026-12-23

[Chook Manor Ltd](https://chookmanor.co.nz) publishes a public Shopify feed
under each collection at `products.json?limit=100&page=1`. Verify NZD and
the collection total on the HTML page, then read the required pages in
order. Missing pages or repeated product identities invalidate coverage.
At most 1,000 products are supported per collection. A list of 100 or more
options on one product is treated as potentially capped.

The feed gives a variant update timestamp with an offset. This storefront
refreshes these times frequently. Entries over two days old or more than
five minutes ahead are skipped. The newest matching timestamp supplies
`meta.latest_data`. No update schedule is promised. A zero price becomes
unknown. Prices exclude any additional delivery charges.

[Terms](https://chookmanor.co.nz/pages/terms-conditions) cover sales,
payment and liability. No open data licence was found. The offline sample
keeps only product identifiers, option labels, timestamps, prices and
online flags from the [drinker listing](https://chookmanor.co.nz/products/metal-poultry-drinker).
No descriptions or images are included.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live collection. The CLI uses `scripts/provenance.py` for JSON envelopes.

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.
