# Source notes

- Primary owner: Adelaide Metro – Department for Infrastructure and Transport, South Australia
- Primary source: https://www.adelaidemetro.com.au/routes-and-schedules/disruptions
- Data licence: CC BY 3.0 Australia with exceptions
- Declared outbound hosts: www.adelaidemetro.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public HTML service disruption index. It gives date labels,
mode icons and exact route codes. The RSS headlines lack the route
lists. The site gives no fixed refresh interval. Require the total,
both tab counts and card counts to agree and reject additional pages.
Skip both copies of a duplicate link and withhold hidden, commented-out
or unreadable listings. Only an explicit “(ongoing)” allows a missing end
date. A blank end after “to” makes the listing incomplete.
Name skipped positions and verified public links before applying filters.
Use direct public notice URLs only. Some entries point to an internal
publishing system. Leave those links unknown. Never request redirects
from the search provider. The date label takes precedence over URL text.

The notice command reads the visible component text, publication time and
optional last update. Ignore HTML comments and withhold notices containing
hidden or struck directions. Its latest_data is the local update if listed,
otherwise the publication time, without an inferred UTC offset. The index gives each listing's dates separately. Neither command
confirms the impact at retrieval time.

The [developer page](https://www.adelaidemetro.com.au/developer-info) links
to CC BY 4.0, while the site copyright page and footer state CC BY 3.0
Australia. The latter is reported for these HTML pages. The fixture
contains four Adelaide Metro listings from 23 December 2026 with adjusted
counts and tracking links removed, plus the W1 notice excerpt. Run
scripts/test_contract.py offline and scripts/smoke_test.py for a live count.
