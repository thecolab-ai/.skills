# Source notes

- Primary owner: Te Whatu Ora - Health New Zealand, via Figure.NZ
- Primary source: https://figure.nz/table/Z01AVVAA8iA6cE4A
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Health New Zealand, Report on Maternity web tool
  (https://tewhatuora.shinyapps.io/report-on-maternity-web-tool/), from the National
  Maternity Collection, extracted 17 September 2025. That site's `robots.txt` bars
  automated access, so this skill never calls it.
- Read from: Figure.NZ, which serves the tool's own CSV files at
  `/table/<id>/download-source-dataset`.

| Command | Table | Search query | Rows |
|---|---|---|---:|
| `place` | `Z01AVVAA8iA6cE4A` | births maternity district | 1,423 |
| `birth-type` | `VqJFLDr9x8iW5Q5u` | births maternity district | 5,048 |
| `carer` | `ar8S5eYJq7L7vyPS` | maternity primary care provider | 1,945 |

- Current edition: found through `https://figure.nz/search/?query=<query>&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the tables. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## Files

- Columns are read by name. The interval columns stand in a different order in the files.
- There are no zeros: a combination with no births has no row (5 of 1,428 for `place`, 188
  for `birth-type`).
- Percentages can be `NA` in `birth-type`: for an unknown district and an unknown birth type.
- Births by place add up to the denominator in every district and year. So do the four main
  birth types; births of unknown type stand outside the denominator.
- Ethnicity is one group per person in this order: Māori, Pacific peoples, Indian, Asian
  (excluding Indian), European or Other. These are not multiple-response figures.
- Deprivation quintile 1 is the least deprived, 5 the most. Parity is the number of earlier births.
- "People giving birth" may include some transgender people, as the source notes.
