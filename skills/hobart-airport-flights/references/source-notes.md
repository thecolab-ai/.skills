# Hobart timetable source

- Primary source: https://hobartairport.com.au/travellers/timetable/
- Authentication: none
- Last verified: 2026-12-27

Both tabs are served by a single [public JSON feed](https://hobartairport.com.au/wp-json/hba/v1/timetable/).
There is no independent row count. The parser checks both arrays and Tasmania offsets.
The board can repeat a flight at the same scheduled time, with different
gate information. Keep both records and count repeats before filtering by
codeshare. No priority between entries is published. Warn on refreshes
older than 15 minutes and reject times over two minutes ahead of UTC retrieval.
The fixture follows the published field layout with synthetic flight details.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a
single live departures query with Python 3.

Robots.txt excludes /search/ and does not disallow the timetable feed.

The public timetable route declares no filters. A dated board with both
arrays present can report an empty direction with exit 0. A populated direction
can still be read independently. Unreadable flights are counted and
identified by direction, position and available flight number. A miss in
a direction with skipped flights exits 6. The airline code comes from
`airline_code`. An unreadable code gives a warning and leaves the rest
of the flight available. Filters use the same board snapshot and run
locally. Repeats use the same normalised flight number as the filter.
