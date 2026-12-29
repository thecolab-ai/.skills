# Source notes

- Primary owner: Cricsheet
- Primary source: https://cricsheet.org/downloads/
- Data licence: Open Data Commons Attribution License 1.0
- Declared outbound hosts: cricsheet.org
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Each request reads the corresponding Australia international ZIP linked
from [Downloads](https://cricsheet.org/downloads/). No disk extraction.
Check the declared match count, file IDs and README index against JSON
version 1.3.0. Validate both archives with the same rules. Report damaged
matches by ID. The last match day across verified files is latest_data,
not a publication date or guarantee of currency. No fixed refresh schedule
assumed. Missing games and later corrections are possible.

A malformed event name, stage or sub-name leaves the match available
without event details. Event searches flag those IDs and return exit 6
when no match can be verified among the candidates.

Exit 2 for bad inputs, no match in a populated index or offset beyond results, 4 for
blocked requests, 5 for outages and 6 for unverifiable archives or no
match amid damaged data. Cricsheet's [licensing](https://cricsheet.org/licensing/)
applies ODC-By 1.0 to JSON. The fixture retains metadata and selected match
fields from files 1528711, 1528712, 1345425 and 1563432. Player data,
officials and deliveries are omitted.
