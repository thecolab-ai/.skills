# Source notes

- Primary owner: Ministry of Education, via Figure.NZ
- Primary source: https://figure.nz/table/hO8mysjpvPKaETRX
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Ministry of Education, "Time series: School leaver destinations
  (2015-2025)" on https://www.educationcounts.govt.nz. That site refuses automated file
  downloads (HTTP 403), so this skill does not use it.
- Read from: Figure.NZ, which serves the Ministry's own workbook at
  `/table/<id>/download-source-dataset`. The file name says `.xls`; it is `.xlsx`.
- Current edition: found through `https://figure.nz/search/?query=school+leavers+territorial+authority&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the table. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## A trap in the workbook: two meanings of "Destination Year"

| Sheets | Used by | "Destination Year" really is |
|---|---|---|
| 16 and 19, by qualification level | `level` | the year after leaving |
| 17 and 20, by subsector | `provider` | the year of leaving, one earlier |

In the workbook read on 30 December 2026, the leavers and the enrolled leavers of subsector
year 2024 equal those of qualification level year 2025, and so on: for all 87 areas and 18
regions, in all ten years, with no exception. Taken at its label, a subsector figure would
be a year out. The skill compares the national totals on every run, puts both sheets on the
year after leaving, and stops if they no longer line up. The last year of the subsector
sheets (2025, 70,786 leavers) has dots only, as their first year after leaving was 2026.

## Layout

One row per year and area, with pairs of number and percent columns and a total. "Auckland-
Name" is a local board. Sheet 19 has "Auckland-Total" rows; sheet 20 has none, so the skill
takes Auckland's row there from the regional sheet, which is the same area. Local boards add
up to Auckland, and districts and regions to "All Leavers", in every year.

Not offered: the sheets on the break between school and study, and the national ones by
gender, ethnicity, school equity group and school qualification.

## The Ministry's notes

- "Excludes students who did not attend a New Zealand school."
- "Data excludes those Private Training Establishments (PTEs) which neither received tuition
  subsidies/targeted training funding nor were approved for student loans or allowances."
- Enrolled "at any time during the year with a tertiary education provider in formal
  qualifications of greater than 0.03 EFTS", or in industry training.
- "The highest tertiary qualification level is used, if the student has enrolled in two
  different tertiary qualification levels the highest is taken."
- "Bachelors and above includes Graduate certs/dips, Honours degree/postgraduate, and Masters."
- "Territorial Authority is based on the location of the last secondary school attended and is
  not the location of tertiary study."
