# Source notes

- Primary owner: vet-n-pet DIRECT
- Primary source: https://www.vetnpetdirect.com.au/
- Declared outbound hosts: www.vetnpetdirect.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
- Data licence: [Shopping use only](https://www.vetnpetdirect.com.au/pages/terms-conditions). The fixture uses synthetic values in the observed storefront structure.

The storefront exposes product handles through `/search/suggest.json`. Read the product's `.json` feed for AUD prices without verified change dates and its `.js` representation for online flags and per-delivery amounts in cents. Join by variant ID, then match the allocation to both a selling plan ID and group ID. Quote the listed amount directly. Skip calculations. These are snapshots with no published refresh schedule.

After an explicit empty suggestion list, the CLI can try a simplified spelling. Missing or mismatched variants, incomplete frequencies, multi-stage pricing and subscription-only offers are listed as skipped. Compare-at prices must agree across both feeds when supplied. A possible 250-variant cap, unknown plan groups or no verifiable rows in a non-empty response cause an error. A code miss with skipped packs is inconclusive and exits 6.

Verified empty suggestions exit 0. Unknown codes in complete products exit 2, blocked requests 4, connection failures 5 and changed or inconsistent data 6. Keep the two source URLs and UTC retrieval times.
