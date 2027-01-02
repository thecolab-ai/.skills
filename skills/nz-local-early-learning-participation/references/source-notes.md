# Source notes

- Primary owner: Ministry of Education, via Figure.NZ
- Primary source: https://figure.nz/table/C5OJ2c9d1z9KuIP1
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Ministry of Education, "Participation in ECE" time series, on
  https://www.educationcounts.govt.nz/statistics/participation. That site refuses
  automated file downloads (HTTP 403), so this skill does not use it.
- Read from: Figure.NZ, which serves the Ministry's own workbook at
  `/table/<id>/download-source-dataset`. The file name says `.xls`; it is `.xlsx`.
  Tables `C5OJ2c9d1z9KuIP1` (councils), `u4ddOZd9yP1l9b8t` (local boards) and
  `smhsJXTojuKC37zS` (regions) share it.
- Current edition: found through `https://figure.nz/search/?query=ece+services&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the tables. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## Layout

- Sheet "Territorial Authority - Board": areas in column B, one column per year from 2000.
  Local boards read "Auckland: Manurewa"; some councils read "Timaru", others "Buller
  District", "Gore, New Zealand" or "Wellington City Council". The skill drops ", New Zealand"
  and "Auckland:" and keeps the rest.
- Sheet "Regional Council": the same. Its title says 2003, but it also has 2000 to 2002, and those
  add up to the national total as well.
- Education regions are left out: their boundaries changed in 2023.
- Checked on 30 December 2026: local boards add up to Auckland, and councils and regions
  to the total, in every year.

## The 2014 change, in the Ministry's words

"For the services that filed through ELI, the data shown in this workbook relates to
attendances in ECE licensed services, not enrolments. This is a change to the definition of
the data and means that the data should not be compared to previous years." Around 40 percent
of services filed that way in 2014; playcentres joined in 2018. In 2022, 90
percent of services reported through ELI; kōhanga reo still filed on paper.
