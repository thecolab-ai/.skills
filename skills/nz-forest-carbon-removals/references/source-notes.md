# Source notes

- Primary owner: Climate Change Commission (NZ)
- Primary source: https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/
- Data licence: CC BY 4.0 (https://www.climatecommission.govt.nz/copyright/), third-party content excluded
- Declared outbound hosts: www.climatecommission.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

The CLI opens the newest report on the index page and follows its "Report figures and data" link. If that report has no data file yet, it uses the one before and says so in `warnings`.

## Tables in the 2026 workbook

Tables are found by figure title and row label, because sheet names and figure numbers change each year.

| Flow | Sheet | Figure | Measured row | Projected row |
|---|---|---|---|---|
| net | TechAnnex - Figures, TechAnnex- Indicators | 36, 37 | Target accounting (Forests) | Government's 2026 projections |
| planting | Chapter 11 | 11.1 | Actual | Government's 2026 projections |
| deforestation | Chapter 11 | 11.2 | Actual | Government's 2026 plan (WAM) |
| inventory | TechAnnex - Figures | 36 | GHG Inventory (LULUCF) | none |

- **Error in the source.** In Figure 37 the afforestation row labelled "Measured" holds projections for 2025 to 2030, and the measured values sit one row higher. This skill reads Figure 11.1 instead, and refuses any row labelled measured whose values run past the report's own year.
- A projected line repeats the last measured year so that the chart joins up. Those points are left out.
- `net` equals `planting` plus `deforestation` for 2021 to 2024.
- The Commission's 2026 forestry summary gives -7.1 MtCO2e for 2024, which matches `net`.

robots.txt excludes `/admin`, `/Security/` and `/_search/`. The site's terms do not mention automated access. The next report is due in July 2027.
