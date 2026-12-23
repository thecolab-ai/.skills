# Australian postcode directory

- Primary source: https://www.matthewproctor.com/australian_postcodes
- Authentication: none
- Last verified: 2026-12-23

Read the page's dateModified, national total and eight state or territory
counts. Reject a directory older than 366 days or more than one day ahead
of the UTC date. The date describes the directory page, not verification
of individual codes. The publisher does not promise a refresh interval.

Read the linked [CSV](https://www.matthewproctor.com/Content/postcodes/australian_postcodes.csv)
and verify unique source IDs and all counts before filtering. The state
lists can include removed records. The CSV status column identifies them.
Keep distinct record IDs even if names and postcodes repeat. Ignore
coordinates and electoral fields.

The fixture uses the page and CSV layouts trimmed to the fields read,
with synthetic entries and adjusted counts. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live lookup using Python 3.
