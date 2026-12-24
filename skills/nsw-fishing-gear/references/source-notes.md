# Source notes

- Primary owner: NSW Department of Primary Industries and Regional Development
- Primary source: https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/perm-prohib-saltwater
- Data licence: State of NSW, CC BY 4.0 unless excluded.
- Declared outbound hosts: www.dpird.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The freshwater page uses the same path with `perm-prohib-freshwater`.
The skill reads the selected public HTML once. The Dateline month supplies
`meta.latest_data`. Update cadence and effective dates are unknown.
A local check rejects future months and warns about dates older than 12 months in
Australia/Sydney. See SKILL.md for attribution and exclusions.

The single-page summaries had 12 saltwater rows and five freshwater rows
at verification. Smaller tables, changed headings or missing shared sections
require review. Malformed individual rows are flagged as partial. No HTML
check can detect every unmarked omission in the publisher’s text.

The `scripts/provenance.py` envelopes use UTC retrieval times. Invalid input
exits 2, missing time zone 3, blocks 4, network failures 5 and unreadable
data 6. Run `python3 scripts/test_contract.py` on the trimmed page extracts
and `python3 scripts/smoke_test.py` to check both live tables.

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.
