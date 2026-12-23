# Source notes

- Primary owner: New Zealand Qualifications Authority (NZQA)
- Primary source: https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/secondary-school-stats/
- Data licence: CC BY 4.0, attribute NZQA (https://www2.nzqa.govt.nz/about-this-site/copyright/)
- Declared outbound hosts: www2.nzqa.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23
- robots.txt allows these paths

## Finding the files

The index page links one page a year (`/2025/`, and `/data-2018/` to `/data-2022/` for older ones). The CLI opens the newest and picks files by name, because folder names change between years:

`{kind}-National-[{group}-]{year}-{yyyymmdd}.csv`

| Command | Kind |
|---|---|
| `attainment --level 1` | `Participation-Qualification-Attainment-Statistics` |
| `attainment --level 2`, `3`, `ue` | `Enrolment-Qualification-Attainment-Statistics` |
| `attainment --level literacy`, `numeracy`, `literacy-numeracy` | `Level-1-Literacy-and-Numeracy-Attainment-Statistics` |
| `subject` | `Subject-Attainment-Statistics` |
| `scholarship` | `Scholarship-Attainment-Statistics` |
| `standard` | `Standard-Attainment-Statistics` (national only; the breakdowns are 11 to 67 MB) |

`meta.latest_data` is the newest academic year; `meta.file_dated` is the date in the file name.

## Definitions from [NZQA's 2026 file guide](https://www2.nzqa.govt.nz/assets/Qualifications-standards/Secondary-school-statistics/2025/Secondary-Statistics-Consolidated-Files-Summary-2026.pdf)

- Pages 20–22 define the three literacy and numeracy rows. Use the published combined row for both requirements. The denominator is Total Student Count, including students who have yet to gain a qualification.

- Rates in the CSV files are proportions to three decimal places. The CLI shows percentages.
- Attainment files count New Zealand domestic students in Years 11 to 13 aged under 19 on 1 January. Subject, standard and Scholarship files also count international and adult students.
- Participation means entered for 80 or more credits at Level 1 or above, including credits from earlier years.
- "Small Cohort" means fewer than 30 students. Results for fewer than 5 are left blank.
- Ethnicity is total response: a student in two groups is counted in both.
- Equity groups come from the Equity Index, which replaced deciles. Private schools and Te Kura are left out. Figures start in 2019.
- Some files are UTF-8 and some use the older Windows encoding. Both are read. Some files write Māori without its macron.
