# Source notes

- Primary owner: Adore Beauty
- Primary source: https://www.adorebeauty.com.au/c/specials/offers.html
- Data licence: Written consent required for commercial use
- Declared outbound hosts: www.adorebeauty.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [Offers](https://www.adorebeauty.com.au/c/specials/offers.html) and
[Clearance](https://www.adorebeauty.com.au/c/specials/sale/clearance.html)
pages link to later pages using `?p=2` and so on. Verify the canonical URL,
contiguous card IDs and the visible count against the expected 50 per page
and the remainder. The published count can lead to unavailable deep pages.
No refresh interval is stated.

Read the desktop display under each product heading once. Embedded data can
list multiple currencies and a single value even when the visible price is
a range. No cart, inventory or detail endpoint is used. Missing or changed
cards fail the page. A block exits 4, outage 5 and schema failure 6.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
check. Fixtures retain trimmed price fields with substitute product names.
