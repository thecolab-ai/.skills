# Source notes

- Primary owner: Australian Computer Traders
- Primary source: https://www.australiancomputertraders.com.au/
- Data licence: Australian Computer Traders. Personal non-commercial use only.
- Declared outbound hosts: www.australiancomputertraders.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET per category page. Verify canonical link, total, navigation and count of thumbnail articles against the observed 24-card page size. Within each article cross-check the full product link and numeric price against the display. The source can report different totals on different pages. A category may include different grades of the same model. Keep each card separate. Use the displayed specification bullets as written, without inferring missing configurations from the title. Reject a conflicting currency. If a thumbnail has an invalid price, identity, grade or duplicate SKU or URL, identify it in skipped and return other verified cards. Missing pages or article counts that disagree with the listing total remain errors.

Count duplicate SKUs and product URLs across the entire page, including
cards that fail another check. Neither copy can verify a unique listing.
The fixture uses illustrative names and identifiers with the observed markup.

Robots.txt asks for one second between requests and excludes rf queries.
