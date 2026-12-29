# Source notes

- Primary owner: The Plant Store
- Primary source: https://www.theplantstore.co.nz/
- Data licence: All rights reserved. See SKILL.md.
- Declared outbound hosts: www.theplantstore.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public collection HTML contains a results grid and a printed total.
Pagination reveals additional cards already in the HTML. A page missing the
total, with a different canonical URL or with more than 6 MB of data fails
closed. The pager link is accepted only for the same collection. Any other
next link fails closed. No site-wide keyword search or arbitrary URL input.

Product pages can publish one Offer or an array under the Product JSON-LD
record. Compare this count with the static selector row count. The latter
can include repeated sizes. A hidden sold-out message in the page template
does not determine the availability of the structured offer.

Fixtures use truncated example markup with synthetic products.

The site’s robots.txt allows reference use, excludes AI training and disallows named crawlers including GPTBot on this path.
