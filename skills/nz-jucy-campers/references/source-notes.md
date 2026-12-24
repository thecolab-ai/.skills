# Source notes

- Primary owner: JUCY
- Primary source: https://www.jucy.com/nz/en/campervans
- Data licence: Travvia, all rights reserved
- Declared outbound hosts: www.jucy.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [NZ sitemap](https://www.jucy.com/sitemap.xml?site=nz&locale=en_NZ) supplies latest_data from the exact directory URL lastmod. Reject missing, unzoned or future dates. Warn if older than 365 days. Change frequency is a sitemap hint only. Actual update cadence unknown.

The single fleet block has a shown/total count, model links and expandable badge lists. Ignore customer reviews and booking controls. Require matching title berths and Sleeps badge, unique paths and names. Skip unverifiable cards by position and model. Fail if none remain or the directory count disagrees. Exit 2 for invalid arguments, 4 for blocks or rate limits, 5 for unavailable requests and 6 for unverifiable data. Fixtures trim two NZ cards to factual labels and links.

Robots.txt excludes filters for sleeps, features and best-for. Only the sitemap and unfiltered directory are used.
