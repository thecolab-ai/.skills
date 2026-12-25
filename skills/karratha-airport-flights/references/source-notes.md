# Source notes

- Primary owner: City of Karratha
- Primary source: https://airport.karratha.wa.gov.au/
- Data licence: No open licence identified
- Declared outbound hosts: airport.karratha.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The homepage has separate Origin and Destination tables. Validate row
classes and header order. Warn if the requested board lacks flights today or tomorrow
or includes dates outside yesterday through two days ahead in Perth time.
The board does not publish a year.
No fixed update interval found.

On verification day the separate /flight-information page differed
on the estimate and landing status for one arrival. Use only the named
homepage snapshot and flag that limitation.

The fixture keeps table structure with invented flights and no logos.
Use scripts/test_contract.py offline and scripts/smoke_test.py for a
live check of both directions.

The airport’s robots.txt excludes search paths. The flight tables are on its homepage.
