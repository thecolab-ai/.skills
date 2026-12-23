# Darwin flight board source

- Primary source: https://www.darwinairport.com.au/arrivals/live-arrivals-board
- Authentication: none
- Last verified: 2026-12-23

Both directions use a single [public JSON feed](https://www.darwinairport.com.au/api/flights).
Read the table's flight, codeshares, airline code, locations, schedule,
estimate, gate and primary remark. There is no independent row count.
Check for both directions and unique direction, flight and scheduled time.

The supplied window spans 50 hours. Its end was 48 hours ahead of the
approximate observation time. Reject windows outside a tolerance of 15
minutes behind or two minutes ahead, without claiming a refresh time.
Like the board, exclude rows scheduled more than 48 hours ahead or where
both schedule and any estimate are more than three hours behind retrieval.

The fixture uses the trimmed feed structure and synthetic flights. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a single
live departures query with Python 3.
