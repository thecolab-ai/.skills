# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/regulation-legislation/vaping-herbal-smoking-and-smokeless-tobacco/compliance-monitoring
- Data licence: CC BY 4.0 unless otherwise specified
- Declared outbound hosts: www.health.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it works

The page has one `article.chart` per measure. Each has a title, a CSV link under `/system/files/` and a
printed list of yearly totals. File names and folders change every quarter, so the links are read from the
page on every call and matched by chart title. Nothing is cached.

Each CSV has a blank first heading, then one column per calendar year, then four quarter rows with uneven
labels (`Apr - June`, `Jul - Sept `). Future quarters are blank. On 30 December 2026 the printed yearly
totals equalled the sum of the quarters for all three measures.

A bad cell, missing quarter or failed download is left out, named in `skipped_records` and marked partial.
If nothing readable is left the command fails. `stale` appears when the newest quarter ended over 200 days ago.

robots.txt excludes `/search/`, `/publications?`, `/news?` and `/information-releases?`. None are used here.

Fixtures are the real chart sections (styling removed) and the three real CSV files, CC BY 4.0. They hold
no personal data.
