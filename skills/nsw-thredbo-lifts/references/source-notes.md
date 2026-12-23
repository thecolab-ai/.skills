# Source notes

- Primary owner: Thredbo Resort
- Primary source: https://www.thredbo.com.au/conditions/lifts-trails/
- Data licence: no open report licence identified
- Declared outbound hosts: www.thredbo.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Only the resort status blocks with section timestamps are read. The page
gives no independent count. The parser compares names, status wrappers
and entries. A missing section cannot be distinguished from seasonal
removal. Verification covered the summer layout. Winter layout is unverified.

The fixture keeps bare status facts in reduced markup, without images,
site copy or design. Run scripts/test_contract.py offline and
scripts/smoke_test.py for fixture checks and one live lookup.
scripts/provenance.py formats JSON. Exit 2 covers no match or invalid input,
3 missing time zone data, 4 blocks, 5 network failures and 6 stale or
unusable reports.
