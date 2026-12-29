# Source notes

- Primary owner: Coffs Harbour Airport
- Primary source: https://www.coffsharbourairport.com.au/arrivals-departures/
- Data licence: Unknown. No open licence found.
- Declared outbound hosts: www.coffsharbourairport.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The page loads an Angular feed from https://www.coffsharbourairport.com.au/flights.php.
The [board template](https://www.coffsharbourairport.com.au/wp-content/themes/salient-child/partials/controller-feed.html)
uses flight_set.flights.flight, leg A or D, operational_date, locations,
scheduled_time, estimated_time and primary_remark. The displayed update clock
comes from the client. The page polls every minute. This CLI requests it once.

The observed window starts about an hour before the local time of the request.
Warn on previous dates and expired windows or windows that started over two hours ago.
Require a nonfuture airport date within the window, a flight list and a scheduled or estimated time in range
for each returned flight. Check duplicates using the same flight number
normalisation as the filter. Withhold conflicting entries for the same
direction, normalised number and scheduled time. This cannot detect every stale estimate or a missing row
since the source publishes no total. board_count counts both directions including skipped entries,
total and returned reflect local filters. No cache. The test sample retains
the feed structure with synthetic flights.

The board template filters by leg. A verified board containing only the other direction exits 0 with a warning. A dated board with a valid window and an empty flight array also exits 0. Exit 2 for invalid input or no match in a populated direction, 4 for access or rate limits, 5 for fetch
failure and 6 for an unverifiable feed or no verified match with skipped entries.
