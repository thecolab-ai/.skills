# Source notes

- Primary owner: Swimming New Zealand
- Primary source: https://www.swimmingnz.org/events-calendar
- Data licence: Swimming New Zealand website terms sections 2.2–2.3
- Declared outbound hosts: www.swimmingnz.org
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no pagination or linked-page requests. Each calendar
list item contains three headings for dates, competition and venue,
followed by a detail link. Single days, same-month spans and cross-month
spans appear. Distinct meets can share a date and venue. Repeated links
or damaged cards are skipped. The source supplies no publication cadence
or calendar-wide total. Only listed items are covered.

The [policies page](https://www.swimmingnz.org/policies-documents) links
the General Website Terms of Use. The fixture trims the live list markup
and substitutes sample facts. No event descriptions or images bundled.
Exit 2 for invalid input or no match, 4 for access limits, 5 for network
failures, 6 for unverifiable data including no match on a damaged listing.
