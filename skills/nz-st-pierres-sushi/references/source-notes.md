# Source notes

- Primary owner: St Pierre's Sushi
- Primary source: https://stpierres.co.nz/menu
- Data licence: All rights reserved
- Declared outbound hosts: stpierres.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The menu page contains seven weekday cards, followed by regular categories.
Count both in `menu_count`. The field labelled price on the regular cards
contains a piece count, size options or an empty string. Preserve it as size.

When matches include an offer, check all seven names against the repeated
homepage carousel entries and require matching desktop and mobile price
and piece counts. `price_source` identifies that page. There is no paging.
No order flow, nutrition pages or branch menus are queried.
