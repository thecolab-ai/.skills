# Source notes

The index page links one workbook, such as `Regulated-airports-information-disclosure-database-to-December-2025.xlsx`
(4.4 MB). It is updated each year between April and June. Two older files on the page (to 2013 and 2015) are not used.
The skill reads the page on every call and keeps the workbook for 24 hours under `~/.cache/thecolab-skills/`,
with its original retrieval time. Reading it takes about 3 seconds.

| Command | Section in the `Database` sheet | Content |
|---|---|---|
| interruptions | 11 | number and hours by service and cause; percent of time ground power was unavailable |
| satisfaction | 14 | 16 questions, two terminals, four quarters and the annual average |
| charges | 17b | average charge per passenger and per tonne of maximum take-off weight |

- Only rows marked `Actual` are used. `Schedule reference` is not a schedule number.
- The total of hours is often blank where the number of interruptions is 0. It is returned as null.
- Ground power is published as a proportion and returned as a percentage.
- Figures are rounded to 4 decimals; the workbook holds binary noise such as 1.233333349.
- Survey scores of 0 stand for no survey, because the scale starts at 1. Two published annual averages (Christchurch,
  international, connections with other flights, 2018 and 2019) count such a quarter as 0.
- The rating scale, survey rules and the meaning of "interruption" are in the determination:
  <https://www.comcom.govt.nz/assets/pdf_file/0029/60995/Airport-ID-Determination-consolidated-to-1-March-2012.pdf>.
- The workbook's `Versions` sheet lists corrections to earlier years.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/airports/regulated-airports-performance-and-data/information-disclosed-by-airports/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
