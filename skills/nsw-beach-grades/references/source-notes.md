# Source notes

- Primary owner: NSW Beachwatch
- Primary source: https://api.beachwatch.nsw.gov.au/public/sites/geojson
- Data licence: CC BY 4.0 unless excluded or otherwise credited
- Declared outbound hosts: api.beachwatch.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the public GeoJSON directory for site names and IDs, then read the
site details chart's CSV download, for example [Rose Bay Beach](https://api.beachwatch.nsw.gov.au/trend/annualgrade?id=93c7a40f-bf76-420d-9c53-2435adda70b9).
The [annual report](https://beachwatch.nsw.gov.au/stateOfTheBeaches) gives
context. The export only labels years. Preserve them as given without
inferring an inspection date or period boundaries. latest_data is the
greatest readable year, including ungraded rows. latest_graded_year is
null when none carry grades. Flag as stale when no grade exists or the
latest grade predates the previous Sydney
calendar year (AEST/AEDT). Retrieval time is UTC.

Both sources are single downloads with no published independent totals.
paging_complete covers these downloads. The first and last years of a
series can vary and silent omissions are possible. Missing years between
the first and last readable years are listed. Site coordinates come from
the directory GeoJSON point. A duplicate identity or year, an unreadable
selected site or a series without usable rows fails. Errors return empty results and exit 2
for invalid or ambiguous names, 3 for missing zone data, 4 for blocks or
rate limits, 5 for fetch errors and 6 for malformed or unavailable data.

The fixtures trim the 23 December 2026 NSW Beachwatch site directory to
two names and IDs and Rose Bay Beach to six years, with separate mixed and ungraded extracts from Blue Lagoon
and Chifley Dam Playground Beach (CC BY 4.0, conditions
linked in SKILL.md). scripts/test_contract.py tests offline. The live
scripts/smoke_test.py also checks One Mile Beach.

A header-only CSV exits 6. Published years marked ungraded remain in the results.
