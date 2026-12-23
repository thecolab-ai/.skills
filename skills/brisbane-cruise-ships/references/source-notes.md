# Source notes

- Primary owner: Port of Brisbane Pty Ltd
- Primary source: https://www.portbris.com.au/en/operations-and-trade/shipping-schedule
- Authentication: none
- Last verified: 2026-12-23

The table loads a single [JSON document](https://www.portbris.com.au/documents/d/port-of-brisbane/shippingscheduledata).
Only rows with wharf BICT are in scope. Date cells include a midnight
placeholder, so arrival and departure each use their own separate time cell.
The parser rejects new response keys, malformed rows, duplicate calls,
reversed berth times and a schedule whose final call has already ended
before today. Future entries do not establish when the file was updated.

The fixture uses the real field layout with synthetic values to avoid
redistributing the schedule. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for one live check using Python 3.
