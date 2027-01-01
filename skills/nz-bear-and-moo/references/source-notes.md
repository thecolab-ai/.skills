# Bear & Moo source notes

- Authentication: none
- Last verified: 2026-12-27

[Bear and Moo Limited](https://bearandmoo.co.nz/collections/cloth-nappies)'s Shopify storefront localises prices. Request
`country=NZ` on both the collection page and its public
`products.json?country=NZ&limit=100&page=1` feed. Verify the canonical URL,
NZD and the Brand filter totals against the paged listing. The collection
metadata endpoint can count more items than the public storefront. Reject
incomplete batches, repeated products and collections over 1,000 products.
If a variant ID recurs, withhold every option sharing that link and report
the conflicting records as skipped.
Report a missing or unlisted vendor against the affected product. Excess
counts for a listed brand still invalidate coverage. Preserve a positive
two-decimal `compare_at_price` separately from the variant price.

Variant timestamps follow page retrieval. Product `updated_at` and
`meta.latest_data` are unknown. Warn on feed times over two days old.
Skip entries over five minutes ahead or with potentially
capped variant lists (100 or more). Zero prices are treated as unknown.

The [terms](https://bearandmoo.co.nz/policies/terms-of-service) cover sales,
stock errors and price changes. No open data licence found. The offline
fixture keeps only identifiers, labels, prices, timestamps and availability
from the [Tranquil Turtles listing](https://bearandmoo.co.nz/products/tranquil-turtles-cloth-nappy-one-size-fits-most?country=NZ).
It omits product descriptions and images. The [robots file](https://bearandmoo.co.nz/robots.txt)
restricts certain filtered and sorted URLs. Neither is used here.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
inserts lookup. JSON envelopes use `scripts/provenance.py`.
