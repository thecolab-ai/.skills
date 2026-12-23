# Brisbane dog off-leash areas

- Authentication: none
- Last verified: 2026-12-23
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/park-dog-off-leash-areas)

The council updates the inventory annually. latest_data comes from
last-updated-custom, a date in Brisbane (AEST, UTC+10 year round).
The CLI rejects future updates and records past update-due-custom.
retrieved_at is UTC. The fixture is a trimmed council record from the
6 October 2026 update, attributed as in SKILL.md.

Exit 2 means invalid input, no matches or offset outside the results.
Exit 4 means blocked or rate limited, 5 a network issue and 6 invalid,
overdue or incomplete data. A partial page has fewer records than the
overall count even if it is the last page.

The portal's LIKE operator matches whole words. For a park name substring
the CLI reads the remaining inventory after other filters (up to five
100-record pages), searches locally and then pages the matches. The source
URL points to the first inventory page. Changed totals or repeat IDs fail.
