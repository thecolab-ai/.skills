# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/about-us/research/telecommunications-research/
- Annual reports: https://www.comcom.govt.nz/regulated-industries/telecommunications/monitoring-the-telecommunications-market/annual-monitoring-report/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Finding the reports

The research page is not in date order, so the period in each title decides which report is
newest. A January to March 2025 report on messaging apps is not part of the series. Each
release page links one PDF. robots.txt excludes only /admin, /dev and error pages.

## Survey tables

`scripts/pdf_text.py` reads PDFs with the standard library. It is adapted from the reader in
`acvm-register-nz`: it also gives each row's height and can read single pages.
`scripts/surveys.py` finds pages headed "Switching providers" or "Changing plans with same
provider" and takes customers from the page corner (RESIDENTIAL or SME). Page numbers are
not used, because they move between reports. A label can wrap around its figures, so each
line joins the nearest row of figures. White text on coloured shapes is ignored. Numbers of
respondents come from the "Base Sizes" pages.

Checked: 64 rows in the July to December 2025 and January to June 2026 reports, none skipped.
The five earlier reports have no such tables.

Published differences between reports: residential mobile plan changes for July to December
2025 are 11% in the first report and 14% in the second. The second says historical figures
were updated to reflect decision makers only.

The survey has about 2,000 residential and 700 small business customers per service in each
wave. The residential margin of error is about 2.2 points and the small business one about 3.7,
for the whole sample. It is larger for the small group who switched.

## Porting

One sentence in the annual report gives the average. The 2025 report (published 29 June 2026)
says 24,400 a month for the year to June 2025. The 2024 report says only "around 20,000 to
25,000", so earlier reports are linked but not read. Quarterly figures from the
Telecommunications Forum are on its own site, which this skill does not use.
