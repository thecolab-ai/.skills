# Source notes

- Primary owner: Parks Victoria
- Primary source: https://www.parks.vic.gov.au/coc-listing
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.parks.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page renders one list of parks with nested notices. Map pins do not
cover every listed park. The CLI uses the list alone and checks the number of
park and notice markers, the end of the page and the absence of pagination.
Inline dates and links stay with their notice. There is no independent total
or publication timestamp to verify upstream omissions or freshness.

The public listing is separate from ParkConnect and booking services.
`scripts/provenance.py` supplies metadata. Invalid input or a missing match
exits 2, blocked access 4, network failures 5 and a malformed page 6.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
trimmed You Yangs example and a live read.
