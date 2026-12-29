# Source notes

- Primary owner: Australian Farmers’ Markets Association
- Primary source: https://farmersmarkets.org.au/find-a-market/
- Data licence: © Australian Farmers’ Markets Association. No open licence identified.
- Declared outbound hosts: farmersmarkets.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The association's store locator uses a GET to /wp-admin/admin-ajax.php
with action=store_search, lat, lng, max_results and search_radius. The
directory page configures up to 200 results and defaults to 50 km. It
provides no paging link or market update timestamps. The HTML page's
modified time does not date the separate search results. The locator
returned the JSON empty string for a 10 km search at -25, 135.
Only that string confirms an empty radius. A bare empty array, other
non-list responses and changed search parameters are format errors.

Read market_days and the hours table independently as the listing template
does. A conflict warning compares weekday names, without interpreting
recurrence or holiday exceptions. The CLI omits contact fields. Compare hours for matching names, cities
and states before local filtering. Keep each listing and its own pin.
The fixture follows the trimmed locator structure with synthetic details.
