# Source notes

- Primary owner: Otago Regional Council
- Primary source: https://www.orc.govt.nz/environment/water-care/water-data
- Data licence: © Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement
- Declared outbound hosts: www.orc.govt.nz, envdata.orc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Page | Content when checked |
|---|---|
| `https://envdata.orc.govt.nz/orcwebcontent/LatestLakeAndRiverLevels.html` | 103 sites: 88 council, 15 marked `(ESNZ)` |
| `https://envdata.orc.govt.nz/orcwebcontent/LatestRainfallSummary.html` | 54 sites: 37 council, 17 marked `(ESNZ)`, `(ECAN)` or `(ES)` |

Each is one HTML table with no paging. A one-cell row names a catchment and its `grouplength` says how many
sites follow. That count is compared with the rows read, and any difference is reported as partial.

## Behaviour

- Units come from the table headings: metres and cubic metres per second. The rainfall table gives no unit. The
  council's dataset definitions for the same stations say millimetres.
- The portal works in fixed UTC+12. The files were stamped minutes after their newest reading on that basis.
- `-` and `NA` become `null`. A row with an unreadable number, link or time, or a time in the future, is skipped,
  named and counted.
- `latest_data` is the newest reading in the table. If it is over 3 hours old, a note says the whole table is out of date.
- Stations with a partner's code in brackets belong to other organisations. ESNZ is Earth Sciences New Zealand, ECAN
  Environment Canterbury and ES Environment Southland. The council's terms may not cover them, so they are named only.
- The council's approved downloads lag these tables by weeks. They suit history, not current levels.
- `envdata.orc.govt.nz/robots.txt` answers 404, so no crawler rules are given for that host.
