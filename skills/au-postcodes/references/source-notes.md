# Australian postcode directory

- Primary source: https://www.matthewproctor.com/australian_postcodes
- Authentication: none
- Last verified: 2026-12-27

Use the visible Last Updated date for `latest_data`. The page's
`dateModified` can lag the dataset and is a fallback only when the label
is absent. Report CC0 when the publisher's dataset licence statement
is present. Verify the national total and eight state or territory counts.
Warn on directories older than 366 days and reject dates more than one day ahead
of the UTC date. The date describes the directory. It does not verify the currency
of individual codes. The publisher does not promise a refresh interval.

Read the linked [CSV](https://www.matthewproctor.com/Content/postcodes/australian_postcodes.csv)
including its published numeric `v` parameter when present.
Check the national size and state counts before filtering. Unknown
states can account for deficits only. Skip malformed records and repeated
IDs with a warning and row numbers including the header. The state
lists can include removed records. A leading word `Removed` in the status
excludes a row regardless of case. Other edit notes are free text.
Keep distinct record IDs even if names and postcodes repeat.
Read the optional `lgaregion` as printed. Ignore
coordinates and electoral fields.

The fixture uses the page and CSV layouts trimmed to the fields read,
with synthetic entries and adjusted counts. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live lookup using Python 3.

The site’s robots.txt excludes /search and permits the postcode directory.

A header-only file exits 6 unless the national total and all eight state and territory counts are zero. A filter miss exits 2 unless skipped rows could hide a match, in which case it exits 6.
