# Source notes

- Primary owner: Victorian Fisheries Authority
- Primary source: https://vfa.vic.gov.au/recreational-fishing/recreational-fishing-guide/catch-limits-and-closed-seasons
- Data licence: © State of Victoria. Personal, in-house or non-commercial use only.
- Declared outbound hosts: vfa.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Fetch one species index then one profile linked from it. Check final URLs,
table structure, fields and source dates. Reject index sizes below 40
marine or 15 native and 9 other freshwater profiles pending manual review.
The site publishes no independent count. Read one rules table plus any
image and caption table pairs. Retain captions and links. Refuse future dates. Warn for either
page older than 730 days. An index update does not date a profile. No text extraction from diagrams.

The offline fixture retains trimmed factual cells and directory links.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
