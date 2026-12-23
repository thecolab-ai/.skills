# Source notes

- Primary owner: Hawke's Bay Regional Council
- Primary source: https://www.hbtrails.nz/ride-our-trails/trail-news-and-alerts/
- Data licence: Copyright Hawke's Bay Regional Council and respective providers. No open licence stated.
- Declared outbound hosts: www.hbtrails.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The unpaged news list contains collapsed articles. The CLI cross-checks each outer article ID, body ID and expansion link. It omits navigation banners, sidebar content, images and external link targets. No linked sites are fetched. The test fixture uses the same structure with synthetic text.

`total_articles` counts the complete list before local filtering and `returned` counts the matches. Missing panels, incomplete markup, ambiguous IDs and unexpected paging give exit 6. Blocks or rate limits give 4 and outages give 5. Missing title dates remain null.
