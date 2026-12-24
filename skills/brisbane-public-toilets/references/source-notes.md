# Public toilet listings

- Authentication: none
- Last verified: 2026-12-23
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/public-toilets-in-brisbane)

This uses only the council's published Brisbane extract. Facility URLs are
links for reference. meta.latest_data is the council data_processed timestamp
in UTC. It does not record an inspection or the age of individual listings.
A daily feed processed more than 72 hours ago fails the freshness check.

Source flag names are retained. For example, keyrequired, mlak24 and
mlakafterhours are distinct. Read them with accessnote. accessible and
ambulant are separate fields. Missing values are null.

Exit 2 covers no matches and invalid filters, 4 blocked or rate limited, 5
unavailable service and 6 malformed, stale or incomplete pages. The fixture
is a trimmed Brisbane City Council record processed 22 December 2026 UTC,
attributed as in SKILL.md.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
