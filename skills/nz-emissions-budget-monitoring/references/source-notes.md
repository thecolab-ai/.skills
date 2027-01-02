# Source notes

- Primary owner: Climate Change Commission (NZ)
- Primary source: https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/
- Data licence: CC BY 4.0 (https://www.climatecommission.govt.nz/copyright/), third-party content excluded. The Stats NZ workbook states CC BY 4.0 on its "Conditions of Supply" sheet.
- Declared outbound hosts: www.climatecommission.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

The CLI opens the newest report on the index page and follows its "Report figures and data" or "Stats NZ Quarterly greenhouse gas emissions by sector" link. If that report has no such file yet, it uses the one before and says so in `warnings`.

## What is read

| Command | Workbook | Sheets |
|---|---|---|
| budgets, list, series | figures and data | Chapter 2, TechAnnex - Figures, TechAnnex- Indicators |
| quarterly | Customised QGHG emissions data | Qtr emissions by sector |

`budgets` uses the rows "Emissions budgets (annual average)" and "Recommended emissions budgets (annual average)" of Figure 2.7. Sector chapters repeat the technical annex figures and are not read. Figures without a time axis, such as the risk ratings and running costs, are not returned.

## Errors and oddities in the 2026 workbook

- Four rows on the Indicators sheet are refused: 47 (wholesale electricity price), 52 (buildings emissions), 348 and 349 (afforestation). They are labelled "Measured" or not at all, while holding projections up to 2030.
- Figure 19 prints electricity demand per metered connection in GWh. About 7,300 for a home fits kWh. The unit is passed on as printed, with a warning.
- The 12-month rolling average for heavy ZEVs in Figure 25 is dated up to 2027-03, after the report was published. A warning says so.
- Figure 2.3 marks its 2025 column "Provisional".
- Figure 2 of the technical annex states no unit.
- Cells holding a placeholder zero before or after a series are dropped, not reported as zero.

"EB4 demo path" is the Commission's demonstration path for the fourth budget. "WAM" is the Government's "with additional measures" projection.

robots.txt excludes `/admin`, `/Security/` and `/_search/`. The site's terms do not mention automated access. The next report is due in July 2027.
