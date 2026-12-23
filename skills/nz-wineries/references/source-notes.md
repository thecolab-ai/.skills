# Source notes

- Primary owner: New Zealand Winegrowers
- Primary source: https://www.nzwine.com/en/winery-directory/
- Data licence: No open licence found. See https://www.nzwine.com/en/legal-disclaimer/
- Declared outbound hosts: www.nzwine.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public GET form uses `filter-region`. Confirm the selected checkbox and
canonical URL on each page. Multi-page results give ranges and totals in
50-card pages. Single pages without counters use the number of cards found.
Reject missing next links, duplicate profiles and changing counts. Stop
with an error after ten pages. `scanned` counts listings before local
filters and `total` gives matches. Completeness refers to that result set.

Profile addresses come only from the “Cellar door address” field.
The region below the profile name can differ from the directory filter.
For instance, Forrest Wines matched Waitaki Valley while its profile
said Marlborough. This is an undated directory with no known refresh
schedule. Omit private contact fields and do not follow external links.

Exit 2 indicates invalid filters or no match, 4 blocked or rate limited,
5 request failure and 6 changed or incomplete structure.
