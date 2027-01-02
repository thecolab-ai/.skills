# Source notes

- Primary owner: Tiaki Wai (formerly Wellington Water)
- Primary source: https://www.tiakiwai.co.nz/water-networks/topic/wastewater-2/wastewater-treatment-plants
- Data licence: © Tiaki Wai. Personal, informational or non-commercial use, with source and copyright acknowledged
- Declared outbound hosts: www.tiakiwai.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

One page for each plant under `/water-networks/topic/wastewater-2/wastewater-treatment-plants/`:
`moa-point-`, `porirua-`, `seaview-` and `western-wastewater-treatment-plant`. All four gave September 2026 when
checked on 30 December 2026.

The report is the accordion item headed exactly `Plant performance`. It holds `Current Status`, `Period`,
`Commentary`, `Discharges`, `Odour Complaints` and `Items of significance`. Any other bold heading, such as
Seaview's `Odour Treatment Project`, is returned in `other_sections`.

## Behaviour

- Other parts of the pages carry older performance statements, so only the dated section is read.
- The index page says each plant is rated compliant, compliant with noted issue, or not compliant. The plant
  pages also write "Non-compliant". The rating is returned as written.
- Joined letters such as the single character for "ffl" and invisible spaces are written out as plain letters.
- `latest_data` is the reporting month (`YYYY-MM`). A note is added when it is over four months old.
- With all four plants, a page that fails is named in `skipped` and the others are still returned. If every page
  fails, the answer is an error.
- robots.txt allows general access. Its content signals say `search=yes, ai-train=no, use=reference` and it
  shuts out named training crawlers.
