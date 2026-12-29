# Source notes

- Primary owner: Southern Discoveries
- Primary source: https://www.southerndiscoveries.co.nz/compare/
- Data licence: No open licence identified. See https://www.southerndiscoveries.co.nz/terms-of-use/
- Declared outbound hosts: www.southerndiscoveries.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET returns the comparison template and a JSON array assigned to
`compareItems`. Decode the array without executing JavaScript. The price
template says “from”. The destination menu uses location, then groups items
by departure. The separate journey details use journeyDeparts. These can
differ. The departure filter follows the menu. Preserve each description
from experienceFoodMenu without assuming inclusion in the starting price. The site gives no clear comparison update date or cadence.

Keep entries distinct even for shared product URLs. Treat missing prices
and invalid fields as named skips and fail on a missing array, an unexpected
second page or a changed price basis. The fixture retains four reduced
entries, omitting marketing copy, media and booking fields.
