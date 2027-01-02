# Source notes

- Primary owner: Transport Accident Investigation Commission
- Primary source: https://taic.org.nz/publications?field_publication_type=6
- Declared outbound hosts: taic.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses

- `https://taic.org.nz/publications?field_publication_type=6` lists the annual reports and
  states how many there are.
- Each report page, such as `/publications/annual-report-2025-2026`, gives the publication date
  and links to the PDF. File names change, so they are always found from the page.
- Robots allows `/publications` and `/sites/default/files/`.

## Where the counts are

| Years | Place in the report | Counts |
|---|---|---|
| 2021/22 on | Figure 1, "The Commission's work" | notifications, active inquiries, reports considered, reports published |
| 2018/19 to 2020/21 | One sentence in each mode's review, and one for the total | notifications |
| 2016/17, 2017/18 | Table 1 | notifications, inquiries opened |
| 2015/16 | A chart | not read |

Figure 1 is read by position: totals sit above "Total", and the split by mode sits above
"Aviation", "Rail" and "Maritime". `scripts/pdf_text.py` is a copy of the standard-library
reader in `acvm-register-nz`. In the 2022/23 figure it cannot prove the numbers are visible,
because shapes overlap them. They are, so the skill reads them and checks the totals.

## Checked 2026-12-30

Ten reports, 2016/17 to 2025/26, were read. In every one the three modes add to the total the
report states, for every count.

| Year | Aviation | Rail | Maritime | Total |
|---|---:|---:|---:|---:|
| 2025/26 | 270 | 234 | 539 | 1,043 |
| 2024/25 | 167 | 226 | 175 | 568 |
| 2023/24 | 214 | 269 | 189 | 672 |
| 2022/23 | 113 | 214 | 97 | 424 |
| 2021/22 | 103 | 265 | 962 | 1,330 |
| 2020/21 | 91 | 199 | 926 | 1,216 |
| 2019/20 | 72 | 238 | 58 | 368 |
| 2018/19 | 95 | 323 | 39 | 457 |
| 2017/18 | 115 | 364 | 329 | 808 |
| 2016/17 | 92 | 420 | 643 | 1,155 |

## Why years differ

- Late 2017: Maritime NZ began sending only what the law requires.
- 2020/21: maritime reporting changed again, and COVID-19 had lowered 2019/20. TAIC says these
  make comparing the two years invalid.
- The Civil Aviation Authority passed on "70 to 100" a year according to the 2021/22 report, and
  "about 200-250" according to the 2025/26 report.
- The 2017/18 report prints last year's aviation count as "947". That is 94 with a footnote mark.
  The skill reads only each report's own year.
