# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/cafes-and-restaurants-with-seating-capacity/
- Data licence: City of Melbourne, CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [portal robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated access to the API paths used here (`User-agent: *`, `Disallow: /api/`). Check that your use is allowed.

Explore v2.1 filters each source on census_year. Compare the full annual
JSON export length to the records endpoint total before filtering locally.
The year is a survey label. The catalogue's processing time is not a survey
date. No rule assumes every venue has both seat types. Preserve each row,
including shared addresses. Report skipped records by annual export position
and trading name when present. A box excludes unlocated rows and flags
partial coverage. No match means no verified record for those filters.

The fixture selects fields from both 2025 exports and an unlocated 2002
seat record. Credit City of Melbourne CLUE, CC BY 4.0. Use
scripts/test_contract.py offline and scripts/smoke_test.py live.
A year with no listed rows exits 0 with empty results. Exit 2 indicates
invalid input or no match in a populated year, 3 missing time zone, 4 blocked
or rate limited, 5 network failure and 6 changed or incomplete data, or no
match when some rows could not be read or located.
