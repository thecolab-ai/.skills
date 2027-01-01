# Source notes

- Primary owner: Earth Sciences New Zealand
- Primary source: https://tsunami.gns.cri.nz/
- Data licence: Personal non-commercial downloads only
- Declared outbound hosts: tsunami.gns.cri.nz, www.gns.cri.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The [publisher overview](https://www.gns.cri.nz/data-and-resources/new-zealand-tsunami-database-historical-and-modern-records/)
explains gaps in the historical record and directs readers to the general
[copyright terms](https://www.gns.cri.nz/contact-us/copyright-and-disclaimer/).
The map's Data Usage page was unfinished. No open licence assumed.
Tests trim the published header and substitute invented rows.

The [map configuration](https://tsunami.gns.cri.nz/app/config/appConfig.json)
points to one [records CSV](https://tsunami.gns.cri.nz/app/data/gns_records.csv).
Only the records file is fetched. Interpret validity and measurement groups
using the [column definitions](https://tsunami.gns.cri.nz/app/config/columns.json)
and certainty using the [labels](https://tsunami.gns.cri.nz/app/config/labels.json).
Read day/month/year with d, m or y specificity. Year or month placeholders
are hidden. The trigger date can differ from a report's dates.

The observation fields `obs_extent_inundation`, `obs_height_max_inundation`
and `obs_height_max_at-inundation` give horizontal extent, height above mean
sea level and height at the inundation limit respectively. Retain the lower
and upper text separately, including any non-observation qualifier. Leave
the vertical reference unspecified for the height at the inundation limit.

No paging, independent row total or known update schedule. A missing final
newline or coverage ending before 2019 prompts an extra warning. An intact
row boundary does not guarantee completeness. Skipped positions start at
one after the header. Duplicate IDs are excluded on both occurrences.

The www.gns.cri.nz robots.txt asks for five seconds between requests and excludes Bytespider. The download uses tsunami.gns.cri.nz.

A header without records exits 6. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.
