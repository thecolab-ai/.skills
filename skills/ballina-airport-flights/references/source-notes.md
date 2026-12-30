# Ballina flight board

- Primary source: https://ballinabyronairport.com.au/flight-information/
- Authentication: none
- Last verified: 2026-12-23

Read the [combined JSON feed](https://ballinabyronairport.com.au/wp-json/bnk/v1/flights).
Cross-check the board's separate requests with leg=A and leg=D.
Warn on older local feed dates. Require a nonfuture date and exact row count.
Withhold all records sharing a flight, leg and schedule combination. The observed board extended
three days forward. Reject older than yesterday or beyond that horizon.
The website may substitute scheduled times for missing estimates or
supply status labels. Only return values present in the feed. Use `actual_time`
for `actual`, keeping boarding times and the primary remark distinct.

The fixture uses the trimmed feed structure and synthetic flights.
Run scripts/test_contract.py offline and scripts/smoke_test.py for
one live departures request with Python 3.
