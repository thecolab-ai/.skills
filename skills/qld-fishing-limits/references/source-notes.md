# Queensland Government fishing rules

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-tidal
- Fresh waters: https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-fresh

One public HTML request per water type. Validate the page heading, update
date, group names, table counts, row counts, columns and exception headings
before searching. Each result includes a whole matching table. Other
rows give context and can describe different species. Metadata counts
all tables and matches on the selected page. No pagination or fetching
linked pages. Age thresholds are local checks only.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for both fixtures and one live lookup. Fixtures are trimmed from the
December 2026 tables above. © State of Queensland, CC BY 4.0.
`scripts/provenance.py` supplies JSON metadata and error envelopes. Exit
codes include 2 for invalid queries, 4 for blocks, 5 for network errors
and 6 for changed, incomplete or outdated pages.
