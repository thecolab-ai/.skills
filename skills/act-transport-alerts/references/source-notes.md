# Source notes

- Primary owner: Transport Canberra
- Primary source: https://www.transport.act.gov.au/news/service-alerts-and-updates
- Declared outbound hosts: www.transport.act.gov.au
- Data licence: ACT Government copyright, restricted reuse
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the server-rendered service updates list or a single linked
page under `/service-updates/`. The index had twelve items and no paging
control on the verification date. No independent total is published.
`paging_complete` covers the requested page only. `total_on_page` counts
all cards before the local filter or one for a detail page. Cards with
invalid fields, duplicate IDs, withdrawn wording or future posting dates count towards `skipped_count` and
make the index partial. The CLI rejects
visible paging controls, mismatched card counts and missing feeds. A complete dated index with only an empty service updates feed exits 0. Service status remains unknown. It cannot
detect an omission by the publisher. There is no live vehicle feed here.

JSON uses `meta` and `results`. On the index `latest_data` is the latest
`posted` date among matches. On a notice it is the structured
`dateModified` value, returned as `modified`. The detail text keeps the
wording in reading order, with HTML and whitespace formatting removed.
The source page has the original layout and links. Detail images retain the source alt text where present. Page generation
time is interpreted as Canberra local time. The CLI warns on pages generated
over 24 hours ago and rejects those more than five minutes ahead. These bounds are local
checks on the page, independent of how old a listed notice is.

Exit codes are 2 for invalid input or no match, 3 for missing zone data,
4 for blocking or throttling, 5 for upstream failure and 6 for unverifiable
data. A removed notice may fail or redirect. Refresh the index for its ID.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for
a single live index request. Fixtures reproduce the observed markup
with invented notices because the publisher restricts redistribution.

Transport Canberra robots.txt excludes /search and requests 20 seconds between page requests.
