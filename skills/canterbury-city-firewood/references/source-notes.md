# Source notes

- Primary owner: City Firewood
- Primary source: https://www.cityfirewood.co.nz/pages/price-list
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.cityfirewood.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public https://www.cityfirewood.co.nz/sitemap.xml links to the
pages sitemap. Require a single same-host pages file with numeric bounds.
Match the price list URL exactly. latest_data is its lastmod timestamp.
No guaranteed validity period or update frequency is given. Treat a
missing or future edit as unverifiable and warn after 366 days.

One further GET reads all three tables without pagination. Match desktop
load sizes to the mobile data labels. Check local charges against the
page introduction. Ignore order links and do not request the checkout.
The fixtures retain a sample of public table rows, with promotional
descriptions replaced, and synthetic sitemap bounds. An unrelated
software installation suggestion in robots.txt was ignored.

Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 fetch
failure and 6 changed or unverifiable data. Total counts readable entries
across sections before filtering. Partial results identify skipped rows
or tables. No match in a partial page is inconclusive.

The robots.txt restrictions on sorted and filtered collection pages do not cover the price list.
