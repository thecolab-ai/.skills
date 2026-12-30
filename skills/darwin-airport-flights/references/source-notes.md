# Darwin flight board source

- Primary source: https://www.darwinairport.com.au/arrivals/live-arrivals-board
- Authentication: none
- Last verified: 2026-12-27

Both directions use a single [public JSON feed](https://www.darwinairport.com.au/api/flights).
Read the table's flight, codeshares, airline code, locations, schedule,
estimate, gate and primary remark. There is no independent row count.
Report empty directions in a valid dated flight array with a warning. Reject missing or malformed arrays. Check for unique direction, flight and scheduled time.
Flag missing codeshares as unknown. Report skipped records by feed position and flight number where readable.
Terminal, carousel and scheduled boarding time come from the same feed.

The supplied window spans 50 hours. Its end was 48 hours ahead of the
approximate observation time. Reject windows over two minutes ahead. If the window is more than 15
minutes behind, warn and apply the rolling filter relative to that snapshot.
Like the board, exclude rows scheduled more than 48 hours ahead or where
both schedule and any estimate are more than three hours behind retrieval.

The fixture uses the trimmed feed structure and synthetic flights. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a single
live departures query with Python 3.

Darwin Airport robots.txt excludes /search/ and leaves the flights endpoint accessible.
