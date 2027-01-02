# Source notes

- Primary owner: Ministry of Justice, via Figure.NZ
- Primary source: https://figure.nz/table/INcMnYzWp2NDizH8
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Ministry of Justice, "Name suppression" data tables, "Published
  16 September 2025". The Ministry's terms
  (https://www.justice.govt.nz/about-this-site/disclaimer-and-terms-of-use/) say "You must not
  carry out any data collection activities (including data mining, data extraction and data
  harvesting)", and its `robots.txt` bars `/assets/`, where the workbooks are. This skill
  therefore never calls that site.
- Read from: Figure.NZ, which serves the workbook at `/table/<id>/download-source-dataset`.
  Four tables share it: `INcMnYzWp2NDizH8`, `iqxwM0E7b8M6EesO`, `Y5eEi4xS9EeWk4Yi`, `UhENw6aeKPhYH4V9`.
- Current edition: found through `https://figure.nz/search/?query=name+suppression&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the tables. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## Layout

| Sheet | Command |
|---|---|
| 1a | `charges` |
| 1b, 1c | `charges --by outcome`, `--by offence` |
| 2a | `people`, `people --by outcome` |
| 2b, 2c | `people --by offence`, `--by demographics` |
| 3a | `people --by sentence` (convicted people) |

3b (demographics of convicted people) is not offered.

- Each sheet has a header row starting "Name suppression type", with ten years of counts
  and then the same ten years of percentages.
- In 1b, 2a and others the suppression type stands only on the first row of its block.
- `-` means the information does not exist; 0 is a real zero. "<1%" means under 0.5 percent.
- Offences are ANZSOC version 2 divisions (17). Reports from before July 2025 used version 1
  (16 divisions) and do not compare.
- "Other proved" includes discharge without conviction and diversion; "Not proved" includes
  acquitted, withdrawn and dismissed charges.
