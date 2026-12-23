# Source notes

- Primary owner: Hydro Tasmania
- Primary source: https://www.hydro.com.au/water/water-information
- Declared outbound hosts: www.hydro.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Data licence: Creative Commons Attribution 3.0 Australia. The fixture
trims Hydro Tasmania's West Coast table to two entries and keeps the
copyright notice. The CLI extracts the lake tables and chart links only.

`latest_data` is Last updated in the lake section. Other sections on the same
page have independent timestamps. No refresh guarantee is published.
The CLI accepts only today or yesterday in Tasmania and reports
`age_calendar_days`. The time zone requires system timezone data.
`listed` counts all waterways before filtering and `returned` counts matches.
Missing readings, incomplete regions, changed row counts or dates outside
that window fail with 6. Recheck the regional counts if Hydro changes its
40-waterway coverage. Unmatched filters return 2, missing timezone data 3,
blocked requests 4 and network failures 5.
