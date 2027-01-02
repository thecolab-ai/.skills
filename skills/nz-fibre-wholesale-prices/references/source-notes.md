# Source notes

The index page links one `Fibre_ID_Pricing_<release>-csv.gz` (727,000 rows). The skill reads the page on every call and keeps the file for 24
hours under `~/.cache/thecolab-skills/`.

- Sections used: `24(i): Pricing - PQ` (Chorus's main area), `24(i): Pricing - ID-only` (Chorus where another company built the local
  network) and `25(i): Pricing` (the other three). One row per measure; the skill joins them by schedule line and month.
- Measures used: `List prices|List Monthly charge`, `List prices|List Connection charge`, `Service description`,
  `Active incentive (Yes/No)`. `ARPU|...` is average revenue per unit, a different measure, and is not returned.
- From August 2024 Enable's prices are in `TEXT_INPUT` as text such as `$85.08`. They are read as dollars.
- Newer Northpower files leave the product name out and give it in the service description. The skill uses that.
- Remarks can run over two lines inside quotes.
- Enable lists `HF2 2G/2G CIR 10/10` and `HF2 4G/4G CIR 10/10` twice, at two prices each.
- Prices are rounded to a tenth of a cent. The file has rounding noise such as 302.5599999999981.
- Chorus writes `$-` in 36 places. It is passed on as a remark, not read as zero.

Fields are described in the
[data dictionary](https://www.comcom.govt.nz/assets/file/0030/343389/Fibre_ID_Data_Dictionary.json).

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/information-disclosed-by-fibre-providers/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
