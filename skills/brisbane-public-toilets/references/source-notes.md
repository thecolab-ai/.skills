# Public toilet listings

- Authentication: none
- Last verified: 2026-12-27
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/public-toilets-in-brisbane)

This uses only the council's published Brisbane extract. Facility URLs are
links for reference. meta.latest_data is the council data_processed timestamp
in UTC. It does not record an inspection or the age of individual listings.
A daily feed processed more than 72 hours ago triggers a warning.

Source flag names are retained. For example, keyrequired, mlak24 and
mlakafterhours are distinct. Read them with accessnote. accessible and
ambulant are separate fields. Missing values are null.
The directory also lists dump points. Keep dumppoint, dpwashout,
dpafterhours and dumppointnote with the facility. The search recognises
Mount Coot-tha with a space or a dash.

A verified zero succeeds. Exit 2 covers invalid filters and offsets past the end, 4 blocked or rate limited, 5
unavailable service and 6 malformed or incomplete pages. The fixture
is a trimmed Brisbane City Council record processed 22 December 2026 UTC,
attributed as in SKILL.md.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

When individual rows are invalid, meta.skipped_count and meta.skipped
identify the omissions. Report the warning with partial results.
Offsets advance by the full source page, including skipped rows.
If invalid rows leave no usable matches, the command exits 6.
