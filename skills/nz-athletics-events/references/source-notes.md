# Source notes

- Primary owner: Athletics New Zealand
- Primary source: https://athletics.org.nz/events/
- Data licence: Copyright © Athletics New Zealand
- Declared outbound hosts: athletics.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The calendar links its [Tribe REST API](https://athletics.org.nz/wp-json/tribe/events/v1/).
GET events with start_date, end_date, page and per_page. Check the
echoed dates and page, totals, continuation and row counts. More than
ten pages requires narrowing the date range. Only public, visible
records with matching UTC and Auckland dates are usable. The API
excluded the 8–10 January 2027 Colgate Games from both the 8–9 and
9–10 January queries. It filters by full containment.

The address and country come from the API venue. Where the city is
missing, look for a place beside dates, an explicit “will be held at”
line or the replacement event in a dated update. Leave unrecognised
prose out. These notes do not change the calendar window.

No refresh interval published. modified_utc is the per-event edit
timestamp. Fixtures trim the response to two factual calendar entries
and adjust pagination. They omit descriptions, media and contact fields.
The calendar footer asserts copyright without a reuse grant.
