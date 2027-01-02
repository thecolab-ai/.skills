# Source notes

- Primary owner: Electrical Workers Registration Board (EWRB), supported by MBIE
- Primary source: https://www.ewrb.govt.nz/resources-2/application-processing-timeframes/
- Data licence: Crown copyright, free reuse with acknowledgement
- Declared outbound hosts: www.ewrb.govt.nz
- Access mode: html-readonly
- Authentication: none
- Request: one public GET, no parameters
- Reuse: https://www.ewrb.govt.nz/about-us/copyright/ says the material "may be used, copied and re-distributed free of
  charge in any format or media" with the source and Crown copyright acknowledged
- robots.txt does not exclude the page. It sets a crawl delay only for Bingbot
- Last verified: 2026-12-30

## Parsing

`#main-article` holds `h2` applicant groups, `h3` categories and `li` entries written as "name: time". The first
number and unit after a colon or a spaced dash is the time. Everything after it stays in `full_text`.

| Field | Meaning |
|---|---|
| `timeframe` | the published time, word for word |
| `amount`, `amount_high`, `unit` | the same time as numbers. `amount_high` is set only for a range |
| `full_text` | the time with any condition the Board attaches |
| `meta.board_notes` | paragraphs above the entries, including the postal delay |
| `meta.site_announcement` | the banner shown across the site, or null |

An entry with no readable time is listed in `meta.skipped` and makes the answer partial. If only such entries match,
the command fails with exit 6 and quotes them. A missing article title or applicant group causes exit 6 so that one group cannot inherit another group’s times.

`meta.latest_data` comes from the page's `article:modified_time`, which has no offset. The site map gives the same
moment with +13:00, so it is read as New Zealand time. The page shows no effective date of its own.

The fixture is the Board's page cut down to the article, the banner and the date. It holds no personal data.
