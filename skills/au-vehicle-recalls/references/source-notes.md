# Source notes

- Primary owner: Australian Government Vehicle Recalls
- Primary source: https://www.vehiclerecalls.gov.au/
- Data licence: © Commonwealth of Australia, departmental copyright terms linked in SKILL.md
- Declared outbound hosts: www.vehiclerecalls.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The RSS channel supplied 50 items at verification. Its size may vary.
The channel gives no independent total, paging contract, build time or
guaranteed update interval. `latest_data` is the maximum item pubDate with
the supplied offset (including daylight saving where applicable).
`total_matches` counts title matches in that response before limiting.
`paging_complete` is false for register coverage even when every item
is shown. A feed with no matches is an explicit unknown (exit 2).

Each detail page is checked against the requested recall number.
`latest_data` here is the original publication calendar date printed
on the page, without time conversion. It cannot establish when the notice
last changed. Counts are affected units as published. Repeated text values
are joined with a vertical bar, and absent optional fields are null.
A missing defect, hazard, date or unit count gives exit 6.
Retrieval times are UTC. Blocked requests give exit 4, unavailable sources 5.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
same parser checks and one live feed fetch. Fixtures use selected notice
facts in simplified markup with shortened titles and synthetic prose.
