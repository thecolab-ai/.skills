# Source notes

- Primary owner: Whakaata Māori
- Primary source: https://www.maoriplus.co.nz/categories/language-learning
- Data licence: Māori Television Service copyright. Personal non-commercial use only. https://www.maoriplus.co.nz/terms-of-use
- Declared outbound hosts: www.maoriplus.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read a single public category page. Its poster links have no text.
Match them in order to the title and slug in the show's page data
embedded in the same response. Parse JSON only. Require a consistent
heading, canonical URL, aligned poster links and one matching list.
Counts and paging cover that rendered category only. No global total.

The latest_data field from scripts/provenance.py is the greatest show
publishDate among verified entries before filtering, in UTC. The page has no stated revision
interval or observation date. Skip future, inactive, expired, repeated or unreadable records and show
their names and count. Fail on mismatched lists or no verifiable rows.
Catalogue metadata does not establish streaming availability.

Invalid category or absent match exits 2, or 6 when skipped entries leave
the match uncertain. A category page that lists no shows exits 6, because
it does not say that there are none.
Blocked or limited access exits 4, network failures 5 and inconsistent
data 6. The fixture retains the page structure with invented
titles, dates and poster paths. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live check.
