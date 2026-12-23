# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/information-disclosed-by-electricity-distributors/
- Data licence: CC BY 4.0
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

## Files

The CLI reads the Commission's disclosure page each time, because file names change
with every release, then downloads one file:

| Command | File (22 December 2026) | Size |
|---|---|---|
| `reliability`, `finances`, `compare` | `EDB_PAT_amp_2026-12-1-csv.gz` (Performance Accessibility Tool data) | 7 MB, 385,000 rows |
| `interruptions` | `EDB_ID_10a_interruptions_2026.09.1.csv.gz` | 4 MB, 79,000 rows |
| `worst-feeders` | `EDB_ID_10vi_worst_feeders_2026.09.1.csv.gz` | 97 KB |

The full disclosure file (29 MB, 736 MB unpacked) is not used: the performance file
holds the same headline figures.

## Checks and traps

- The causes do not always add up to the published total. A gap within rounding (0.005 minutes or
  0.0005 power cuts, and no more than 1%) counts as agreement. A larger one is named in `meta.warnings` with both figures.
  Unplanned figures are sums of causes, so they are null when the gap is over 1%.
- 18 company-years leave some causes `NA`. All of them still add up to the total, so those causes were nil.
- The summary return equals post-tax base return plus incentive and wash-up effects
  for all 348 company-years.
- Rows whose source is not `ID` are forecasts from asset management plans and are skipped.
- A few raw interruptions start after the March year end; the latest is 15 May 2026.
- `interruption_identifier` names the interruption, not the row: 79,000 rows are about 67,000
  interruptions. Records are grouped by company and identifier. 28 identifiers are used
  again more than a day after the power was back, some months later: each use is kept apart.
- Rows that look identical are separate groups of customers, not repeats. Waipa Networks has
  1,902 of them, and its rows add up to its published yearly minutes only when all are counted.
- A blank start, end, customer count or customer minutes makes the answer incomplete, with a
  count in `meta.warnings`. Ranking by size adds a second warning, as an unknown cannot be ranked.
- `NA` means not disclosed and becomes null.
- Company changes come from the Commission's data dictionary (`EDB_ID_Data_Dictionary.json`).
- Terms: <https://www.comcom.govt.nz/using-our-website/copyright/>, CC BY 4.0 by
  default. robots.txt bars only `/admin`, `/dev` and error pages.
