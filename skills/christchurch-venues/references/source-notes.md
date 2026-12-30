# Source notes

- Primary owner: Venues Ōtautahi
- Primary source: https://venuesotautahi.co.nz/sitemap.xml
- Data licence: Copyright Venues Ōtautahi. No open licence identified.
- Declared outbound hosts: venuesotautahi.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the single XML sitemap and select public /whats-on/ links. The dated
lastmod field describes page edits. Update frequency is unknown.
Fetch only a selected listed URL, check its canonical link, match both
event headers and read the optional information panel above the description.
Check for a separate Show Information panel after the description and
a single street address beside the map link. Map links are never fetched.
Ignore hidden schedules and map addresses. Report individual malformed
sitemap records by slug or position. A repeated event slug fails the
lookup even if one of its modification dates is unreadable.
Unsupported layouts, incomplete responses and blocked requests fail closed.
No dynamic calendar, purchase, enquiry or external links are fetched.
See https://venuesotautahi.co.nz/terms-conditions for published terms.

A sitemap without event links cannot verify the schedule and exits 6.
