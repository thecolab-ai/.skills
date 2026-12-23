# North Queensland Airports flight boards

- Primary source: https://flights.nqa.au/v1/flights
- Authentication: none
- Last verified: 2026-12-23

Both airport boards request the same JSON feed. Check the original array
length against the feed count before selecting public flights. Only records
marked P are eligible. Only the public status label is used. As on the boards,
strip D or I and a single leading zero before a digit on gate and belt numbers.
The flight board is a rolling window with no promised duration.

Reject stale flags, source timestamps older than 15 minutes, generation times
more than two minutes in the future, and unexpected pagination or shape.
There is no polling or persistence. The fixture keeps the public field layout
with synthetic flight details to avoid redistributing airport content.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a
single live Cairns lookup with Python 3.
