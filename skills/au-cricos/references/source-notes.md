# Source notes

- Primary owner: Australian Government Department of Education
- Primary source: https://data.gov.au/data/dataset/cricos
- Data licence: CC BY 2.5 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [resource description](https://data.gov.au/data/api/3/action/resource_show?id=f0597b1f-459b-4aa9-8d08-591d3bc1eeae)
gives the snapshot date. Reject future dates and exports over 50 days old
(a local cutoff). Validate the fixed URL and byte count before reading the
Courses and Course Locations CSV members in memory. The ZIP is unpaged.
The accompanying purpose statement defines duration, fees and expiry.
Only locations linked to the requested course are relevant. The provider
code and institution name must agree across both files.

Exit 2 covers invalid or unmatched codes. Exit 3 requires Sydney time zone
data, 4 signals blocked requests, 5 network failures and 6 invalid data.

The fixtures trim the 1 December 2026 Australian Government Department of
Education CRICOS resource and two CSVs (CC BY 2.5 Australia). The tests
recreate a smaller ZIP with an adjusted byte count. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
fixture and one live course.
