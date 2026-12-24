# Source notes

- Primary owner: National Offshore Petroleum Titles Administrator
- Primary source: https://gis.spatial.nopta.gov.au/gis/rest/services/Public/Titles_and_Permits/FeatureServer/0
- Data licence: CC BY 4.0 with exceptions under NOPTA website terms
- Declared outbound hosts: gis.spatial.nopta.gov.au, public.neats.nopta.gov.au (link validation only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Query FeatureServer layer 0. Check the ID list against GeoJSON batches of
100, including when a box is set. Skip missing or ambiguous features by ID
and flag incomplete coverage. Reject transfer limit notices. Never send
local search text to the source. Validate links against each title number
without fetching them. Null FieldName, BasinName, LastReDate and ExpiryDate
are common. Use UTC midnight epoch milliseconds and preserve the source
status even if the date has passed. No refresh schedule established.

The sample retains three records with reduced rings, credited in SKILL.md.
Check offline with scripts/test_contract.py and live with scripts/smoke_test.py.
