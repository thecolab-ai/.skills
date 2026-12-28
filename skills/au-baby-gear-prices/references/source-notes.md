# Source notes

- Primary owner: Baby Village and Baby Kingdom
- Primary source: https://www.babyvillage.com.au/
- Data licence: No open licence stated
- Declared outbound hosts: www.babyvillage.com.au, www.babykingdom.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read public Shopify product suggestions from `/search/suggest.json` at
[Baby Village](https://www.babyvillage.com.au/) and
[Baby Kingdom](https://www.babykingdom.com.au/). A search can return zero
suggestions at one shop. Both empty also succeeds.

Suggestions publish price ranges without currency. On 27 December 2026 the
Cub and Vista V3 ranges matched the stores' product pages. The variant
`compare_at_price` is separate from the current asking price.

Fetch `/products/{handle}.json` once per retailer to compare. Require exact
handles and AUD currencies and reject duplicate variant IDs and lists of
250 or more variants as potentially truncated. Compare barcode strings of
8 to 14 digits preserving zeroes. This checks equality only. No checksum
or catalogue identity validation. No refresh schedule is published.

Skip individual malformed rows and both copies of duplicate identifiers.
If only a price range or AUD reference amount is invalid, report that field
in `meta.skipped` and keep the verified listing or variant. A skipped price
field does not affect the variant count or barcode comparison.
A single malformed row can leave one shop with no usable records. Never
report this as an empty search. Multiple rows with none verifiable, or a
partial result with no usable records across both shops, fail. If either source fails,
discard both sets of results. A product 404 without a rate limit exits 2.
An access refusal
exits 4, network failure 5 and changed data 6. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks. Fixtures
retain the observed fields with sample identities.

Product `updated_at` can reflect request time. Omit it from provenance.
Variant timestamps also matched retrieval to the second at both stores. Leave `updated_at` null.

Both stores’ robots.txt files point to the [Baby Village](https://www.babyvillage.com.au/agents.md)
and [Baby Kingdom](https://www.babykingdom.com.au/agents.md) agent policies.
Identify agent requests. Server requests and remote or hosted browsers
require Web Bot Auth. This CLI does not sign requests.

A verified response listing no suggestions succeeds with empty results.
