# Source notes

The index page links `EDB_ID_Full_<release>-csv.gz`: every disclosure of every lines company since 2013, 29 MB gzipped and 736 MB
unpacked (2.76 million rows). The skill reads the page on every call, keeps the gzip for 24 hours under
`~/.cache/thecolab-skills/`, and only parses lines with `Existing Zone Substation`. The first call takes about 6 seconds, later ones 4.

- Schedule 12b(i), "System Growth - Zone Substations", filed with each company's asset management plan. One row per measure.
- Numbers are in `value` (unit MVA), choices and remarks in `text_input`. `[Select one]` is an unfilled form field and becomes null.
- 2026 file: 756 substations of 27 companies. Nelson Electricity's last entry is for 2025; Network Tasman bought it from 31 March 2026.
- Vector gives no low figure for 10 years ahead (118 substations).
- Vector's Woodford (2025) has a remark in the row of a figure; the remark is ignored.
- For about 210 substations available capacity is not installed capacity less peak load. Companies may count load that can be
  moved elsewhere, or write 0 in place of a negative figure. The figures are passed on as disclosed.
- 50 of the 113 substations marked constrained in 2026 also give spare capacity above zero. A warning names them.
- In 11 cases the low 10-year figure is slightly above the high one. Also passed on.
- A separate GeoPackage holds locations. It is not used: many points have no name, and its names differ from this file's.

Definitions are in schedule 16 of the
[information disclosure determination](https://www.comcom.govt.nz/assets/Uploads/Electricity-Distribution-Information-Disclosure-Determination-2012-consolidated-13-August-2026.pdf):

| Term | Meaning, shortened |
|---|---|
| Current available capacity | further demand load, in MVA, forecast to be able to be added at peak times in the current year until a capacity or security constraint |
| Installed operating capacity | N: all transformers working. N-1: after an outage of the largest item or circuit |
| Capacity constraint | peak load greater than the total continuous rated capacity |
| Security constraint | peak load greater than the installed operating capacity |

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/information-disclosed-by-electricity-distributors/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
