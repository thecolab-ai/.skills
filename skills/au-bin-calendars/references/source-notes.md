# Source notes

- Primary owner: LoopedIn Councils for participating councils
- Primary source: https://apps.impactapps.com.au/ku-ring-gai/calendar
- Missing or invalid council fallback link: https://loopedincouncils.com/waste-collection-calendar/
- Data licence: No open licence found
- Authentication: none
- Last verified: 2026-12-23

Council pages with embedded address calendars and corresponding API roots

- [south-burnett](https://www.southburnett.qld.gov.au/Living-Here/Resident-Information/Waste-Services/Waste-Collection-Services) uses https://south-burnett.waste-info.com.au/api/v1/
- [redland](https://www.redland.qld.gov.au/Bins-waste-and-recycling/Use-waste-recycling-and-green-bins) uses https://redland.waste-info.com.au/api/v1/
- [qprc](https://www.qprc.nsw.gov.au/My-Neighbourhood) uses https://qprc.waste-info.com.au/api/v1/
- [ku-ring-gai](https://www.krg.nsw.gov.au/Community/Waste-and-recycling/Bin-collection-calendar) uses https://ku-ring-gai.waste-info.com.au/api/v1/

The address search uses property_search.json with query[address_i_cont].
Use only the exact match, compare the returned address again on
properties/{id}.json, and omit IDs, addresses and other suggestions.
Request the annual calendar with start, end and new_layout=true.
These endpoints have no calendar pagination or annual total.
Require the expected series for all_collections or no_organics, weekly
days matching their anchors, and continuous fortnightly dated series
covering the year. Ignore date padding outside the requested month.
Reject irregular calendars instead of deriving dates. Only regular bin
events are returned. The service may omit changes or send stale data.
The fixture trims a South Burnett year and substitutes a fictitious address.

Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
check. Errors exit 2 for input or no exact match, 4 blocked, 5 unavailable,
6 incomplete, changed or unsupported calendar.

The LoopedIn Councils robots.txt allows its directory, while the four waste-info.com.au hosts disallow automated access to all paths. Check permission before use.
