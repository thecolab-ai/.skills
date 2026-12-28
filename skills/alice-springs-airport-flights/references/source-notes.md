# Alice Springs flight board source

- Primary source: https://www.alicespringsairport.com.au/traveller/flights/arrivals
- Authentication: none
- Last verified: 2026-12-27

Both directions use a single [public JSON feed](https://www.alicespringsairport.com.au/api/flights).
Read the table's flight, codeshares, airline code, locations, schedule,
estimate, gate and primary remark. The feed also lists terminal, carousel
and aircraft type on some rows. Preserve the codes without expanding them.
The reader identifies malformed or duplicate rows by position and flight number
when available. A miss with unreadable rows or a redirected board exits 6. There is no independent row count.
Report any unlisted direction and check for unique direction, flight and scheduled time.

The supplied window spans 50 hours. Its end was 48 hours ahead of the
approximate observation time. Warn when over 15 minutes behind and
reject windows more than two minutes ahead, without claiming a refresh time.
Like the airport table, include every flight of the selected leg (A or D).
The codeshare array is omitted for some flights.

The fixture uses the trimmed feed structure and synthetic flights. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a single
live departures query with Python 3.

The airport’s robots.txt excludes /search/, which this flight feed does not use.

A valid board listing no flights in the requested direction exits 0 with empty results. Flight status remains unknown.
