# Source notes

- Primary owner: NZ On Air
- Primary source: https://www.nzonair.govt.nz/search/?search_type=decisions
- Data licence: © NZ On Air, https://www.nzonair.govt.nz/copyright-and-terms-use/
- Declared outbound hosts: www.nzonair.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the funding decisions tab of the public search with `search_type=decisions`,
`ordering=-date`, `q` and one-based `p`. The parameter `page` alone repeats
page 1. Check pagination against the result total. The HTML detail panels
contain the decision month and optional breakdowns. No update cadence is
assumed. The fixture trims a [TVNZ query](https://www.nzonair.govt.nz/search/?search_type=decisions&q=TVNZ)
from © NZ On Air to decision fields.
