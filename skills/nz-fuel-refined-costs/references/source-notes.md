# Source notes

The index page links one workbook, `Fuel-price-monitoring-Data-to-<day>-<Month>-<year>.xlsx`. The
name changes with each release, so the skill reads the page and takes the newest. The workbook has
one sheet, `Fuel_Price_Monitoring_Data`: `DATE` (text, day/month/year, sometimes without a leading
zero), `FUEL_TYPE` (`91`, `95`, `Diesel`), `REFINED_COSTS`, `RETAIL_PRICES_AVG`.

The units and what each figure includes come from the notes in the PDF report published beside it
(`meta.explanatory_report`). That report also has the Commission's own average price-cost spread
by year, with its warning that the spread should not be read as profit. The workbook has no spread
and this skill does not work one out.

On 30 December 2026 the page said the report moves to a monthly cadence in 2027, with the next on
20 January 2027.

The page is read on every call. The workbook is kept for 24 hours under
`~/.cache/thecolab-skills/` with its original retrieval time.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/fuel/quarterly-monitoring-reports/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
