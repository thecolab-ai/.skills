# Source notes

- Primary owner: Baby Village and Baby Kingdom
- Primary source: https://www.babyvillage.com.au/
- Data licence: No open licence stated
- Declared outbound hosts: www.babyvillage.com.au, www.babykingdom.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read public Shopify product suggestions from `/search/suggest.json` at
[Baby Village](https://www.babyvillage.com.au/) and
[Baby Kingdom](https://www.babykingdom.com.au/). A search can return zero
suggestions at one shop. Both empty gives an input error.

Fetch `/products/{handle}.json` once per retailer to compare. Require exact
handles and AUD currencies and reject duplicate variant IDs and lists of
250 or more variants as potentially truncated. Compare barcode strings of
8 to 14 digits preserving zeroes. This checks equality only. No checksum
or catalogue identity validation. No refresh schedule is published.

If either source fails, discard both sets of results. An access refusal
exits 4, network failure 5 and changed data 6. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks. Fixtures
retain the observed fields with sample identities.
