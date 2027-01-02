# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/about-us/corporate-publications/health-and-independence-reports
- Data licence: CC BY 4.0
- Declared outbound hosts: www.health.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it works

`scripts/report.py` reads the index of reports, opens the newest online version and lists its numbered figures.
`scripts/cli.py` picks the figure by its title, because figure numbers and file names change every year. In the 2025
report these are Figure 15 (age group), Figure 16 (ethnic group) and Figure 17 (district map).

- The 2024 report had no district figure. If a later one has none either, `district` fails and says so. It never
  answers from an older report without saying so.
- The district file has a blank line before the `National` row, and no macrons. Names are returned with macrons.
- The data comes from Health New Zealand's Virtual Diabetes Register, which reads hospital, laboratory, retinal
  screening and prescription records of people enrolled with a primary health organisation. The report says it gives
  an estimate, does not actively include undiagnosed diabetes and tries to exclude gestational diabetes.
- The map itself uses Eagle Technology material and is not copied. Only the published rates are returned.

On 30 December 2026 all 21 district rows, 77 age cells and 44 ethnicity cells were read. The national 46.7 and the
25 to 34 rates (14.8 and 24.8) match the report's text.

Fixtures are the real CSV files, the report's diabetes section and three index entries, CC BY 4.0. They hold published
rates only.
