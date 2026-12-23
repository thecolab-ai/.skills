# Source notes

- Primary owner: Wilson Parking New Zealand
- Primary source: https://www.wilsonparking.co.nz/sitemap.xml
- Data licence: Copyright Wilson Parking, all rights reserved
- Declared outbound hosts: www.wilsonparking.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each request reads one public XML urlset or a canonical location HTML page.
No paging or cache. Search totals exclude two-part area pages. Update
cadence unknown. The sitemap's lastmod is page metadata. Location pages
do not date the grid. See [disclaimer](https://www.wilsonparking.co.nz/legal-information/disclaimer/).

The rates accordion can be headed Parking Rates or Car Park Details.
It contains payment headers, flex rows and a separate conditions block.
Unexpected wrappers around price rows can hide or cancel a price, so the
parser skips that product. Keep extra day notes and any holiday
and monthly hours shown. The details block is plain text. No linked terms
are fetched. A malformed product is skipped if another tariff grid
can be verified. Quote-only sites and pages with no verified grid fail. The fixtures
retain trimmed structural markers with invented site names, hours and prices.
