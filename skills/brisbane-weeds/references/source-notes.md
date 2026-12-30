# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/brisbane-weeds
- Data licence: © Brisbane City Council 2022, CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The portal publishes a daily extract of the council weed identification
tool. Read the metadata and the full JSON export with `limit=-1`. Require
the advertised row count. The fixture contains selected fields from six
council records under the licence above.

`latest_data` is the council's local last-updated date. `modified` is the
catalogue timestamp, which can reflect metadata changes. Allow two minutes of clock skew across Brisbane midnight. Warn after two
days without a daily update. No individual observation dates are supplied.

Keep separate botanical entries for repeated common names. Skip every
copy of an identical projected record and flag incomplete rows. Blank
aliases, flower colours and flowering times are valid unknowns.
Return family and origin as published, treating placeholder column names
as unknown. Ignore a trailing colon when matching a family name.
The deciduous flag is converted from true/false text to a boolean or null.

An empty export succeeds. Exit 2 indicates invalid input or no match in a populated export, 4 blocked or rate limited,
5 network failure and 6 unverifiable data. An incomplete list with no
verified matches exits 6. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a full live read.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
