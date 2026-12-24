# Source notes

- Primary owner: Manly Fast Ferry
- Primary source: https://www.myfastferry.com.au/manly-circular-quay/
- Data licence: Manly Fast Ferry copyright, no open licence identified
- Declared outbound hosts: www.myfastferry.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the hourly grids before the fares section and check wharf order,
day headings, contiguous hour numbers, minute order and cell counts.
An empty minute cell is padding. Keep the two schedules distinct.
The December notice is a historical cross-check recorded on verification,
not a second live fetch. No fixed refresh schedule was found.

The fixture uses actual header markup with invented departures.
Run scripts/test_contract.py offline and scripts/smoke_test.py to check
the published grids.
