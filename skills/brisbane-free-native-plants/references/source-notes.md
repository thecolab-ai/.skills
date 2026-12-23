# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/free-native-plants-species
- Data licence: © Brisbane City Council 2025, CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au, www.brisbane.qld.gov.au (program link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the dataset metadata then its Explore v2.1 JSON export with limit=-1
in council index order. Check identity, licence, row count and index uniqueness.
A count mismatch fails the lookup. If an index repeats, skip every row
sharing that index and mark the remaining results partial.
The verified export contained 26 entries across six groups, matching the council
program tables. The fixture retains five rows and original metadata. Tests adapt
the advertised row count to this subset.

The modification timestamp applies to the dataset. No fixed refresh interval
is assumed. Flag data over 365 days old. Paging complete means the entire
export was received. Report unreadable entries separately and never infer no
match from an incomplete list. A failed request yields an error with a retry
hint when supplied. No cache or nursery directory lookup.
