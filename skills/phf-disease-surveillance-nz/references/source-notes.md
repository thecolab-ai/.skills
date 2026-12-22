# Source notes

- Primary source: https://raw.githubusercontent.com/ESR-NZ/Notifiable-Diseases-Annual-Dashboard-/main/data/National_Total.csv
- Outbound host: raw.githubusercontent.com
- Authentication: none
- Last verified: 2026-12-22
- Terms: the "Terms of Use" in the README of https://github.com/ESR-NZ/Notifiable-Diseases-Annual-Dashboard- and of
  https://github.com/ESR-NZ/covid_in_wastewater. Both are CC BY 4.0 and allow access by software.

## Notifiable diseases

| Option | File | Split column |
|---|---|---|
| none | `National_Total.csv` | |
| `--by age` | `National_Age.csv` | `Age Group (year)` |
| `--by sex` | `National_Sex.csv` | `Sex Group` |
| `--by ethnicity` | `National_Ethnicity.csv` | `Ethnic Group` |
| `--by district`, `--district` | `DHB_Total.csv` | `DHBName` (19 former DHB areas; Capital & Coast and Hutt Valley are combined) |

All have `Disease`, `Report Year`, `Case Count` and `Case rate per 100,000`. The rate can be the word `suppressed`.
45 diseases, 2006 to 2025. The 2025 figures were added on 6 October 2026. The skill flags the data as stale when two
full years have passed since the newest year ended.

The source also has files that split each district by age, sex or ethnicity. They are not used: the counts are tiny and
most rates are suppressed.

## Wastewater

`ww_national.csv` and `ww_regional.csv`, weeks ending Sunday, from June 2021. The README calls the main column
`copies_per_person_per_day` but the files call it `copies_per_day_per_person`. The skill expects the name in the files.

On 22 December 2026 only Auckland, Bay of Plenty, Wellington, Canterbury and Otago had current data. The other ten or so
regions stop between June and August 2024. A national file older than 28 days is flagged as stale.

`variants_last_two_weeks.csv` has no date column and was last changed on 20 December 2024, so it is not offered.

## Error codes

2 bad input, 4 blocked or rate limited, 5 source unavailable, 6 file changed or damaged.
