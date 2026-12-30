# Source notes

- Primary owner: Fremantle Markets
- Primary source: https://fremantlemarkets.com.au/meet-our-traders
- Data licence: Copyright Fremantle Markets. All rights reserved.
- Declared outbound hosts: fremantlemarkets.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public page per command, with the corresponding lastmod from the
[website sitemap](https://fremantlemarkets.com.au/sitemap.website.xml)
as latest_data. The sitemap says weekly change frequency, without a
guaranteed refresh schedule. Flag dates over 90 days old.

The menu layout stores each trader's area in its PRICE slot. Join title,
area and description by section and item number. Extract only the restricted
stall label pattern. Exact stall searches compare each code separately.
directory_total includes skipped entries. matches and paging cover verified
entries only. A damaged item is identified by its source indices and readable
name. Gaps in the source numbering fail the directory check. The directory showed 142 entries on verification.
The trading hours page has a regular section and separate annual notices.
Keep a verified year if another annual notice is unreadable. Require
regular hours and at least one readable holiday section.
Warn when the published holiday years have passed. Keep the source's wording and
spellings and do not infer missing dates.

scripts/test_contract.py uses synthetic examples. scripts/smoke_test.py
also checks each public page.
