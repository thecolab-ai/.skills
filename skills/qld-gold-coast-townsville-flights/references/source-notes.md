# Source notes

- Primary owner: Queensland Airports Limited
- Primary source: https://web-data.qldairports.com.au/gcal/data/QALFlights.xml
- Data licence: Airport website terms restrict reproduction and commercial use. Personal use only.
- Declared outbound hosts: web-data.qldairports.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [Gold Coast board](https://www.goldcoastairport.com.au/fly/flight-information)
and [Townsville board](https://www.townsvilleairport.com.au/fly/flight-information)
declare a public XML snapshot in `window.flightInfo`. One GET reads
[OOL](https://web-data.qldairports.com.au/gcal/data/QALFlights.xml) or
[TSV](https://web-data.qldairports.com.au/tsv/data/QALFlights.xml).
The board renders more rows from this same file. The data host's robots
file returned 404. The two airport sites publish empty disallow rules.

Only flights explicitly marked public Y are candidates. The CLI uses
the public message field directly. It omits staff fields, aircraft details
and actual times, which can contain scheduled times for cancelled flights.
The website can derive a display label from an estimate and the schedule.
At Gold Coast it groups international departure gates under International.
The source supplies local timestamps without offsets. The CLI adds +10:00.

Latest data is the root snapshot time. The ten-minute warning is a local
freshness check with one minute of future clock tolerance. No caching.
A board with no public flights exits 0 with no results. Flight status stays unknown.
Exit 2 covers no matches on a populated board or invalid input, 4 blocked requests, 5 network
errors and 6 unverifiable boards. The fixture uses invented flights.
