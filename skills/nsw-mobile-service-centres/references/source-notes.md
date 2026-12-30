# Source notes

- Primary owner: Service NSW
- Primary source: https://www.service.nsw.gov.au/mobile-service-centres/all-mobile-service-centre-routes
- Declared outbound hosts: www.service.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

- Licence: © State of New South Wales (Service NSW) 2025, CC BY 4.0 with exceptions.
- Cross-check: [mobile centre map](https://www.service.nsw.gov.au/mobile-service-centres).

Read the whole HTML table, then request one title from the public
`/jsonapi/snsw_location/mobile_store` feed with status 1 for the total
in meta.count. The map dates omit years. Only the table supplies visit
details. The first map page must identify the requested query and return
one mobile store when populated. The second page has the same total and
a different offset. Count after splitting line breaks, including skipped visits.
On 22 December the publication
listed 257 visits in 160 rows. Repeated towns can have different venues.
The trimmed sample includes unusual opening times and inconsistent
postcodes. Starts before 6am or finishes from 10pm are flagged locally.

On 26 December 2026 a nonmatching title filter on the map returned an
empty data array, count 0 and only a self link. The live schedule was populated.
A blank table succeeds only with that zero response for the full active-store
query. A filtered self link cannot confirm an empty schedule.
Exit 2 for no match in a populated schedule, 4 blocked, 5 network failure,
6 for an unverifiable
match, incomplete schedule, future update or disagreement with the map count.
Bad cells and inconsistent dates or hours appear in meta.skipped with their
row position and published details. Valid visits remain available.
Warn for past-only matches and after 180 days. This
freshness limit is a local check. The service can change at short notice.

Robots.txt excludes /search/ and /search-results, which this lookup does not use.
