# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/gudg-7rih
- Data licence: No separate dataset licence stated. See SKILL.md.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

City Services and Parks and Conservation Service assets are captured through handovers and field audits. The [jetty inventory](https://www.data.act.gov.au/d/j7ex-4d6a) also covers wharves and piers. The portal gives no fixed update interval.

The CLI checks table identity, columns and row count using the Socrata view before reading one bounded download. Over 1,000 rows or a count mismatch fails validation. A verified zero-row table exits 0 with no results. Total counts all source rows before filtering. The portal rowsUpdatedAt value supplies latest_data and is flagged stale after 90 days. Asset edits may be much older.

A bad row or repeated ID is named in skipped. If no verified match remains and a skipped row might match, the command exits 6. Invalid inputs and known no matches in a populated table exit 2, access limits 4, network failures 5 and unverifiable data 6.

Fixtures contain three selected assets and trimmed view metadata per source. Tests adjust the full metadata counts for these subsets.

The ACT data portal’s robots.txt asks for one second between requests.
