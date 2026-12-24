# Source notes

- Primary owner: Hairhouse
- Primary source: https://www.hairhouse.com.au/store/sitemap.xml
- Data licence: No open licence identified. See SKILL.md.
- Declared outbound hosts: www.hairhouse.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public store sitemap supplies branch slugs with lastmod offsets.
The skill fetches only the sitemap or a single `/store/{slug}` page.
Check the Australian business record against the requested URL and
visible salon heading. Extract the published service names and price
labels from the salon blocks. Include the service subheading immediately\npreceding a price row, such as Express Styling for smoothing. Do not follow booking links.

The observed layout has three Cut & Style, four Styling and seven Colour
entries. A different layout or missing salon panel gives an error. Verify
the site before changing these counts. There is no price timestamp.
Fixtures trim the markup and substitute a sample branch and prices.
