# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## File

`https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/kiwisaver-statistics/annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx`

- 139,819 bytes, "Annual KiwiSaver dataset 2025-2026", published 30 September 2026. Figure.NZ republishes the same
  file byte for byte; this skill reads it from Inland Revenue.
- Sheets read: `Payments to providers 2` (rates), `Payments to Providers 3` (contributed), `Govt contributions 1` (age)
  and `Govt contributions 2` (income).
- Sheets, titles and headings are checked before a figure is read. If one changes, the answer is exit 6.
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/www.ird.govt.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.
- `robots.txt` blocks only `/temp`, `/sitecore` and `/app_data` (read on 30 December 2026).

## Meaning

- `source_notes` in each answer is the sheet's own technical notes, so it follows the edition.
- Rates and shares are stored as fractions. The CLI multiplies by 100; shares are rounded to two decimals.
- A blank cell in `Govt contributions 1` is a group that cannot get that result, such as members under 16.
- The total in the government sheets (3,468,257) and in `contributed` (3,546,055) differ: the second counts
  everyone who was a member at any time in the year.
- The income sheet uses total income, including investment income, from the tax year before.
