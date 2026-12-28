# Source notes

- Primary owner: Araluen Arts Centre
- Primary source: https://araluenartscentre.nt.gov.au/whats-on
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: araluenartscentre.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the public grid, excluding the featured carousel. Require a matching canonical URL and, for populated grids, sequential positions and a final row marker. An isolated invalid or duplicate listing is counted and identified by position, with title and slug when readable. Missing row numbers or a misplaced final marker invalidate the grid. The grid is a snapshot with no stated refresh interval. No paging observed.

Fetch only a selected grid link and check the title, dates and weekdays. Preserve line order in Times and Prices. Different sessions can have distinct price categories, extras or school conditions. Some entries describe memberships. Optional fields return null when absent. Never infer free entry or apply discounts. Ticketing Policy can precede the first heading in Extra information. Accessibility and Rating can appear only in image alt text. No booking service is contacted.

The centre’s robots.txt asks for ten seconds between requests, including separate runs.

The empty fixture preserves the grid message returned for `?event-category=99999`. The command still requests the unfiltered grid and rejects redirects that add a category.
