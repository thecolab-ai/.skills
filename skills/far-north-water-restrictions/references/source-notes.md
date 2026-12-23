# Source notes

- Primary owner: Far North District Council
- Primary source: https://www.fndc.govt.nz/Services/Water/water-supply-restriction-levels
- Data licence: Copyright Far North District Council. See SKILL.md for terms.
- Declared outbound hosts: www.fndc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public page contains an overview followed by a paragraph per supply.
There is no paging. The CLI checks all eight distinct names and requires a
level from 1 to 4 with non-empty wording before applying the town filter.
It compares the visible update minute with the structured dateModified
timestamp, including the New Zealand daylight saving offset. The 30-day
warning threshold is a local check. No publishing cadence is assumed.

On 23 December 2026 the overview still described no restrictions despite
two Level 2 entries. The council's [18 December announcement](https://www.fndc.govt.nz/Whats-New/Latest-news/news-items/2026/december/water-restrictions-on-the-way-for-hokianga)
also named both Hokianga schemes. The CLI reports what the live listing
says without substituting historical announcements.

The JSON envelope from `scripts/provenance.py` includes the source URL,
retrieval time and an empty results array on failure. Exit codes are 2
for invalid input, 4 for access blocks, 5 for unavailable sources and 6
for inconsistent dates or an incomplete or changed page.
