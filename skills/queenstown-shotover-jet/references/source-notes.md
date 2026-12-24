# Pass conditions and prices

Primary source: https://www.shotoverjet.com/prices/individual/
Authentication: none
Last verified: 2026-12-23

Four sequential GETs for the terms, FAQ, individual and family pages.
Compare the two unpaged trip details tables. Use the FAQ for check-in
by transport, age bands and holiday exception. Require the repeated FAQ
arrival instructions for each transport to agree on address and lead time.
The total visit duration is separate. The daily homepage banner
is out of scope. The trip details, FAQ and terms carry no effective dates.

Results contain the URL, inclusive last travel date and decimal NZD strings
per pass. Compare validity with the Pacific/Auckland calendar day. Return
only verified prices. Hidden row groups are withheld. Metadata includes conditions, shared ordinary trip
details, totals, retrieval time in UTC, skipped entries and partial flag.
A single verified schedule can remain when the other is missing. Conflicting
schedules are withheld. No caching. Fixtures use trimmed structures with
substitute facts to exercise qualification checks.

Exit 2 on invalid input, 4 on block or rate limit, 5 on other network failures
and 6 when page identity, terms or FAQ conditions cannot be verified.
