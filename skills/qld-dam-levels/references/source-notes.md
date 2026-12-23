# Seqwater source notes

- Authentication: none
- Last verified: 2026-12-23
One public GET of https://www.seqwater.com.au/dam-levels retrieves the
storage table. The other tables cover different measures. There is no
pagination. The parser checks the headings, at least 25 distinct dams
and agreement with the separate card view before filtering locally.
`meta.total_dams` counts all listed dams, `returned` counts matches and
`paging_complete` covers the source table. Retrieval time is UTC.

Seqwater updates levels throughout the day. The six-hour limit is a local
freshness check. The CLI allows five minutes of clock skew. JSON failures
use the same provenance from `scripts/provenance.py`, empty results and
an error with exit code 2 for input, 4 for blocks, 5 for network errors
or 6 for parsing and freshness failures.

The fixture keeps two rows of observed facts and trimmed table markup.
Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for the fixture checks and one live lookup.
