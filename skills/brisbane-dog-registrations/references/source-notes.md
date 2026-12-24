# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/current-animal-related-permits/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the Explore v2.1 catalogue entry for current-animal-related-permits,
then its JSON export grouped by permit name, status, breed and suburb.
The export has no pages. Grouped records responses can report a total
limited to the page size. Instead, compare all exported counts including
non-dog permits to the catalogue records_count before filtering.

The catalogue provides data_processed without a fixed update schedule.
The 90-day warning is a local freshness threshold. The fixture contains
selected council aggregates including null labels and a separate Dog Permit.
Tests use a reduced total for these groups. No individual records are read.
