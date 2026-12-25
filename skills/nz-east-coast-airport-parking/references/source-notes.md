# Source notes

- Primary owner: Hawke’s Bay Airport and Gisborne Airport
- Primary source: https://hawkesbay-airport.co.nz/parking-your-car/
- Data licence: © Hawke’s Bay Airport and Gisborne Airport. No open licence found.
- Declared outbound hosts: hawkesbay-airport.co.nz, gisborneairport.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The second page is https://gisborneairport.nz/parking-and-transport/car-parking.
Neither airport states an update interval. Make one GET per selected airport.
Allow at least three seconds between Napier requests and ten for Gisborne
as specified in robots.txt. Stop on rate limits.

Read the visible Napier parking-table divs by both headings and column
attributes. Keep the under-15 wording and the short stay limit. For Gisborne
read the parking-fees table only. Reject changed labels, partial rows and
missing supplemental notes. No calculator forms or plate lookups are used.
Fixtures use trimmed markup and illustrative prices and conditions.
