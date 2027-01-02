# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Files

Under `https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/kiwisaver-statistics/`:

- `annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx`, published 30 September 2026. `Transfers 3` is a grid of month by
  June year from 2021-22; `Transfers 4` has the yearly totals from 2012.
- `monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx`. `Scheme Transfer` has the last 13 months, November 2025 to
  November 2026 when checked. It is updated every month.
- Sheets, titles and headings are checked before a figure is read. If one changes, the answer is exit 6.
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/www.ird.govt.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.
- `robots.txt` blocks only `/temp`, `/sitecore` and `/app_data` (read on 30 December 2026).

## Meaning

- The printed yearly totals equal the sum of the printed months for every year from 2022 to 2026.
- The eight months that are in both files had the same figures on 30 December 2026.
- Not counted: moves within the provisional period (8 weeks), scheme mergers, and moves between complying funds.
- The monthly sheet says that its figures are total transfers out.
