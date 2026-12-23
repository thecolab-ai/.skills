# Source notes

- Primary owner: Mōkihinui-Lyell Backcountry Trust
- Primary source: https://oldghostroad.org.nz/travel-times-distances/
- Data licence: Trust copyright. No open licence identified.
- Declared outbound hosts: oldghostroad.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each read checks the rendered article and the corresponding public
WordPress page metadata. Page 202243 supplies times and page 202234
supplies status panels. Verify the advertised JSON link and the canonical
page URL. latest_data comes from modified_gmt, the UTC page edit time.
There is no stated refresh interval. No cache or paging. Coverage is
always partial because conditions cannot be verified.

Require contiguous endpoints and all labelled panels. Changed units,
unrecognised labels, unexpected counts, missing dates or future page
dates fail with exit 6. Exit 2 means invalid input or no match. Exit 4
means blocked or rate limited. Exit 5 means unavailable. Discard failed
results. The skill does not access bookings.

Fixtures preserve the markup of one section from each page, with sample
names, durations and notice content. scripts/test_contract.py expands
these for offline checks. scripts/smoke_test.py also checks the live
travel page and its edit time.
