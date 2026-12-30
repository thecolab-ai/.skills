# Source notes

- Primary owner: New Zealand Chess Federation
- Primary source: https://compete.newzealandchess.co.nz/
- Data licence: No explicit open licence identified.
- Declared outbound hosts: compete.newzealandchess.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET, no filtering form or AJAX. The WP Event Manager instance advertises
a page size and disables pagination. Check visible wrappers against action
links and date spans. Skip individual unreadable or repeated cards, fail
on unaccounted cards or changed paging, and report partial even below
the page limit. Category slugs come from `event_listing_category-*` classes
on the cards. The publisher gives no full count or refresh date.
latest_data is the latest printed tournament date among verified cards.

The calendar lists both single dates followed by a bare dash and ranges
where only one endpoint has a clock. Preserve the printed times.
For example, the Bay of Plenty Rapid detail page and listing both show
6 pm on 27 February 2027 without an end time. This does not establish
the first round time. The fixture trims banners and layout from three cards.

A calendar without verifiable entries exits 6. Exit 2 on invalid filters or no visible match in a populated list, 4 for blocks and rate limits,
5 for upstream failure and 6 for malformed listings. Wholly past listings carry a warning.

The calendar’s robots.txt asks for ten seconds between requests.
