# OurAirports Australia

- Primary source: https://ourairports.com/countries/AU/
- Authentication: none
- Last verified: 2026-12-23

Check the Airports badge count against the country CSV. Require exact
headers and reconcile the raw row count before filtering. Skip all copies
of a duplicated identifier and rows with invalid fields, including missing
timestamp offsets. Identify skips by data row and identifier. The source
keywords field supplies alternative names such as Tullamarine. The country
export uses 1 and 0 for scheduled service where the global
[data dictionary](https://ourairports.com/help/data-dictionary.html)
describes yes and no. Preserve missing codes, municipality and elevation.
The site describes nightly exports but individual records can be much older.

The fixture uses four public domain records, omitting links and keywords,
with a reduced badge count. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live code and country count check with Python 3.

A header-only export with a matching zero country count exits 0. Coverage remains unknown. A count mismatch exits 6.
