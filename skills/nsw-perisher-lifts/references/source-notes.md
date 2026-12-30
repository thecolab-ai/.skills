# Source notes

- Primary owner: Perisher Blue Pty Ltd
- Primary source: https://www.perisher.com.au/reports-cams/reports/lift-report
- Data licence: Personal non-commercial use only. See https://www.perisher.com.au/terms-and-conditions
- Declared outbound hosts: www.perisher.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A single public page lists the status legend and area tables. No paging,
account, cache or fixed refresh interval. The heading switches between “Lifts expected to
open today”, “Lifts expected to open tomorrow” and “Current Lift Status”. None gives a date or update time. JSON has `meta.report_date` null and omits
`latest_data`. The retrieval time describes the request only.

The first cell of each table heading may have no closing tag. Read the status
image labels and matching icon URLs against the legend and retain full lift names. Hours are source
strings or null when missing or unreadable. The synthetic sample uses the
observed structure without resort data.

`meta.total` counts report rows before filtering. `published_totals` contains
the resort's own counts by status. `returned` counts matching records in
`results`. A partial result flags unreadable or duplicate rows, missing hours
and discrepancies with those counts. Do not treat inconsistent totals as
verified counts.

Exit 2 means invalid input or a filter miss on a populated report. Exit 4 signals blocking or rate
limiting, 5 an unavailable source, 6 changed format, unexpected pagination, truncation or no match
in a partial report. JSON failures include `error` and an empty results array.

Perisher robots.txt asks for two seconds between requests.
