# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/planned-temporary-road-occupancies
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the dataset metadata followed by its JSON export. Select only the
published road and schedule fields. No pagination is required. Check the
export length against records_count and reject duplicate certificates.
The processing timestamp in UTC describes the dataset as a whole. Fail
if it is in the future and warn if older than 72 hours.

The fixture contains two selected rows from the council export processed
22 December 2026 UTC. Its metadata count is reduced to match the sample.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
