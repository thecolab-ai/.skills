# Source notes

- Primary owner: The Avo Tree Limited
- Primary source: https://theavotree.co.nz/shop-avocados/
- Data licence: No open licence identified
- Declared outbound hosts: theavotree.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the single public Shop Avocados grid without using cart or account
functions. Match each card to its product link, sort price and stock flags.
The shop can override an out-of-season label with a variety-specific CSS
notice. Keep both. The price date and update schedule are unpublished.
Paging completion covers this grid only. Changes to checkout pricing,
delivery and custom selections on product pages are outside this source.

The [terms](https://theavotree.co.nz/terms-of-use/) cover online sales and
subscriptions. The trimmed fixture uses the shop's price and state fields
and abbreviated size labels, without pictures or marketing copy.
The voucher fixture keeps only the gift voucher from the populated grid
on 26 December 2026 to exercise the local exclusion. An intact grid with no cards
also reports zero boxes. Stock remains unknown.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live page. The CLI uses `scripts/provenance.py` for JSON envelopes.
