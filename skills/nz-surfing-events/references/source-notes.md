# Source notes

- Primary owner: Surfing New Zealand
- Primary source: https://surfingnz.co.nz/events-page/event-enter-calendar/
- Data licence: © Surfing New Zealand. No open licence identified.
- Declared outbound hosts: surfingnz.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the HTML season heading, Updated date and monthly paragraphs up
to the permit caveat. The advertised events API returned zero events on
verification day despite a populated calendar. Series recaps repeat or
extend the monthly list, so they are excluded.

Month headings without a year belong to the titled season. Explicit prior
years take precedence. Check month order and cross-month spans. Reject
future revisions, unrecognised calendar layouts and incomplete responses.
Skip individual malformed entries within recognised months and report
their month, position and listing text. Require at least one valid entry.
Keep Surfing NZ event links from the monthly list without fetching them. No fixed refresh interval was found. See
https://surfingnz.co.nz/policies-and-docs/ for publisher policies.
