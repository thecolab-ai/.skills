# Source notes

The page links one workbook whose name carries its date, such as
`Initial-observations-on-pricing-in-the-water-sector-Data-3-December-2026.xlsx` (0.6 MB). The skill reads the page
on every call and keeps the workbook for 24 hours under `~/.cache/thecolab-skills/`, with its original
retrieval time. The page also shows a dashboard from the same workbook; it is not read.

| Sheet | Use |
|---|---|
| Data | one line for each territorial authority |
| Sources | what each column means and where it comes from; the wording is returned in `meta` |
| Change log | versions and dates; the newest date is `latest_data` |

- The heading of the supplier column carries the year, such as `(2026/2027)`. It gives `charge_year`. The average charge is described
  as the "annual estimated water supply and wastewater charge" for the same year.
- Most estimates come from Water Services Delivery Plans. Watercare's is its mean revenue per residential connection. Those for Tiaki Wai
  were given to the Commission on request, and IAWAI's come from its Water Services Strategy.
- Shares are stored as proportions (0.0168) and returned as percentages (1.68).
- Supplier types: IBU is an in-house business unit; WSCCO is a water services council-controlled organisation, for one
  council or several.
- `Network density` is left out. It is connections divided by network length, both of which are returned.
- Version 2 (3 December 2026) corrected Watercare's figures.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/water-wai/water-sector-performance-and-data/initial-observations-on-pricing-in-the-water-sector/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
