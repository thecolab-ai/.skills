# Source notes

- Primary owner: City of Greater Geelong
- Primary source: https://www.geelongcity.vic.gov.au/whats-happening/events
- Data licence: Council terms apply, no commercial reuse
- Declared outbound hosts: www.geelongcity.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one HTML page per request. Search uses the public search_api_fulltext
query and a zero-based site page. Check the echoed keyword, card count,
links, venue field when present and pager. Event URLs use the council
host and the event path segment from a listing. Alongside the title,
venue and published schedule, read the Cost list and the Categories
and Facilities tags from their own sections. Do not request
maps, ticketing links, forms or contact details.

The sample is synthetic because council content is restricted. The
offline tests check multiple pages, missing venues, absent dates, malformed
pages and network errors. Live smoke uses a broad keyword. Exit 4 signals
blocked or limited access, 5 a transport failure and 6 changed or
incomplete data, including removed pages.

A verified empty listing exits 0. No events listed for this search. Other dates unknown.

The trimmed empty.html fixture retains the echoed zzzqxyv987654 input and
no-results panel from the 26 December 2026 search. Check the final event
path, keyword and page before reading either cards or this panel.
