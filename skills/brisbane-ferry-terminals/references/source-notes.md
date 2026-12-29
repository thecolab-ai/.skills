# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/ferry-terminals
- Data licence: Creative Commons Attribution 4.0 for council records only
- Declared outbound hosts: data.brisbane.qld.gov.au, translink.com.au, jp.translink.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Read the council catalogue and one records page. Match both counts and
unique stop IDs to the published Translink stop links. Skip malformed records
and all copies of a duplicated stop ID. If this leaves no readable match,
exit 6. Use geo_point_2d
for map features. The annual coverage end and update due fields govern
freshness. Warn about snapshots older than 400 days or past due. The catalogue
revision can be later than the records update. Individual inspections can
be years older. Council warns of omissions and recent operational changes.

The third GET reads the Brisbane ferry statements under Ferries at
https://translink.com.au/travel-with-us/accessibility/accessible-services.
The public stop links are returned only. Fixtures use four reduced council
records (© Brisbane City Council, CC BY 4.0) and a synthetic service page.
An empty register succeeds. Unmatched filters on populated data exit 2, access refusals 4, network failures 5 and changed
or incomplete records 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

Translink’s robots.txt excludes /search/ and /api/, outside the accessibility page used here.
