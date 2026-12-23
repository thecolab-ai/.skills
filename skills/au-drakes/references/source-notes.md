# Source notes

- Primary owner: Drakes Supermarkets
- Primary source: https://drakes.com.au/stores/
- Data licence: No open licence identified.
- Declared outbound hosts: drakes.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public store locator uses a GET to /wp-admin/admin-ajax.php with
action=store_search, lat, lng, max_results and search_radius. Its 25-result
option and km radius determine the server-side search. It returns a list
without a next link, count beyond the cap, or update timestamp. The public
locator is the provenance URL to avoid echoing user coordinates there.

Read store_opening_hours, a week of HTML lines, rather than the often
empty hours field. Source addresses can be incomplete. No data from
accounts, email fields or a map provider is used. Fixture values are
synthetic in a trimmed copy of the locator response structure.
