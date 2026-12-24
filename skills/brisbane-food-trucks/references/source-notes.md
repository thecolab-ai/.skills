# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/bne-food-trucks-bookings/
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the [catalogue](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bne-food-trucks-bookings)
and full `/exports/json` file. No pagination. Check record count and reject
duplicates by vehicle ID, location ID, day, start and finish. The CLI
keeps adjacent bookings separate and omits promotional bios and dietary claims.

The catalogue's daily update date can precede the local day of processing.
The CLI requires a current or future slot. It warns if processing was over
36 hours ago or the update date is more than two local calendar days old.
This allows for the overnight period before the next refresh.

Fixtures contain selected fields of six bookings in the 22 December 2026
extract © Brisbane City Council, CC BY 4.0. The catalogue count has been
adjusted to that sample.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
