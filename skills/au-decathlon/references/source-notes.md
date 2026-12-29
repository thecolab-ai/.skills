# Source notes

- Primary owner: Decathlon Australia
- Primary source: https://www.decathlon.com.au/
- Data licence: Limited website use. No commercial exploitation rights granted.
- Declared outbound hosts: www.decathlon.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read `/c/sitemap_1.xml` for category paths. Skip the empty `/c/.html`
entry and report its count separately. Preserve usable links without
timestamps. Skip invalid links, bad dates and ambiguous duplicate paths by
position. On category and product pages read public page properties in the
embedded Next.js JSON. Check canonical URLs before using the data.

Only `seoProducts` is used for preview rows. Report `seoProductCount`
and `category.numberOfProducts` separately. The second can even be lower
than the number of preview rows. Do not extrapolate availability or prices
from these counts. Check product currency and item identity against the
model and require a matching price on at least one item. The page state
cache time is unrelated to price updates. No known update schedule.

Fixtures trim the observed structures and substitute examples. No
catalogue content or customer data is bundled.
