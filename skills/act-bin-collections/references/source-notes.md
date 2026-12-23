# Source notes

- Primary owner: ACT Government City Services
- Primary source: https://www.cityservices.act.gov.au/recycling-and-waste/bins
- Data licence: ACT Government copyright, restricted reuse
- Declared outbound hosts: www.cityservices.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page contains a suburb selector, 14 calendar grids at last
verification and service alerts. Each selector option points to a grid.
The next-month command requests the same page with SQ_CALENDAR_VIEW
and SQ_CALENDAR_DATE. Each date comes from a day link and its bin events.
A calendar month is complete when every date is present in order.
Unexpected or missing bin types, unknown dates, incomplete split suburbs
and page generation times over 24 hours old or five minutes ahead fail.
These are local checks. The publisher gives no per-event update time.

Use this calendar for household dates. On 23 December 2026 the ACT
open-data table jzzy-44un still listed four Charnwood zones. The
[official service change](https://www.cityservices.act.gov.au/news/news-and-events-items/april-2025/new-household-waste-collection-service-provider)
and current selector show one. The calendar also shows shifted holiday
events. No holiday dates or suburb schedules are calculated locally.

JSON uses `meta` and `results`. Zone totals count selector options.
`paging_complete` applies only to the requested month. `page_generated`
uses Canberra time and `retrieved_at` is UTC. The calendar month and
dates belong to the source. Exit codes are 2 for invalid input or no
match, 3 for missing zone data, 4 for blocks or throttling, 5 for upstream
failure and 6 for unverifiable data.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live page. The fixture follows the page structure with invented events
and zones because redistribution is restricted.
