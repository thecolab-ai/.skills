# Source notes

- Primary owner: Royal Agricultural Society of New Zealand
- Primary source: https://www.ras.org.nz/events/
- Data licence: © RAS New Zealand. No open licence identified.
- Declared outbound hosts: www.ras.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The calendar advertises The Events Calendar API. One GET to
https://www.ras.org.nz/wp-json/tribe/events/v1/events requests the calendar
month, page 1 and up to 50 entries. Check the echoed month and total against
the records. Fail on extra pages, inconsistent counts or an unreadable month. Skip and
identify isolated malformed events. A miss with skipped events exits 6. Empty venue arrays
are unknown. Exclude venue fields unless the venue itself has publish
status, even for published events. Return four-digit venue postcodes as text. Read only a single unambiguous
six-digit NAIT National No from the event description. No personal organiser
fields or descriptions are returned.

Record revisions are modified_utc, with no fixed update cadence. Compare
date labels with recurring URL dates where present. Description keywords
can flag possible changes but do not determine actual status. The Buller
January 2027 listing has 2026 in its link. The January 2027 National Horse
& Pony Show notice says NO SHOW and has identical UTC and local values.
The API and listing page disagree on the end date. Compare both local
timestamps with their UTC values using the record's declared zone. Some
UTC+12 records have a 13-hour difference. Keep the published API dates
and flag the discrepancy. See the publisher's policies at
https://www.ras.org.nz/about/our-rules-regulations-and-policies/.

A verified empty listing exits 0. No shows listed for this month. Other events unknown.

The January 2001 response captured on 26 December 2026 in
`empty-month.json` contains an empty events array, zero total and pages,
and a rest_url echoing the month. Check the final request URL as well.
