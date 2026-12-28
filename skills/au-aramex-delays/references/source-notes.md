# Source notes

- Primary owner: Aramex Australia
- Primary source: https://www.aramex.com.au/our-services/network-service-updates/
- Data licence: Aramex Australia copyright, see SKILL.md
- Declared outbound hosts: www.aramex.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public page reads the seven columns from mainContent to build its
suburb list. Check the duplicate table in the fallback panel against it
and count the rows just once. There is no independent row total. Conflicts
within the table are real and must remain visible. Ignore the JavaScript
template. The hidden panel-nodelays element also occurs on populated
pages, including the 52-row update dated 24/12/2026 18:17 PM. Its
presence alone cannot establish that the board is empty. The negative
fixture missing-rows.html preserves both headers and the timestamp from
that update with all data rows removed. An empty result requires two
clean matching tables and the plain panel markup without an inline
hiding style. It gives no assurance of delivery status.
No form submission or separate map request is needed.

The source does not specify a refresh interval. Warn for dates more than
seven calendar days behind UTC as a local freshness limit. Table headers
and structure are trimmed from the page. Localities and delays in the
fixture are invented because the site reserves copyright.
