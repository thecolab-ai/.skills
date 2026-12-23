# Source notes

- Primary owner: City of Gold Coast
- Primary source: https://admin.cogc.envirosys.net.au/esys/rest/dataview/findDataByDataViewName?name=WEB_Wet_Weather_Alerts_24hours
- Data licence: Copyright Council of the City of Gold Coast
- Declared outbound hosts: admin.cogc.envirosys.net.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public map's “Predicted water quality and recent results” layer makes
one GET with Content-Type application/json;charset=UTF-8. No account,
cookies or keys. Use only its 24-hour view. Check warnings, errors,
row bounds, header order and units. Do not retain internal metadata.

Group by pointName and take the latest sampleDate, which the map calls
the prediction's “As at” timestamp. The lab test date comes from Test
Sample Date instead. Preserve the part of the prediction before the dash
as the source category. Return only unqualified numeric counts and fail
closed on missing or invalid readings. Local timestamps are inferred
from the council's Queensland location. Allow two hours of publication
lag beyond the four-hour update cycle.

The fixture uses the trimmed wire format with invented locations,
timestamps and measurements. The council retains copyright over its
published material. See the terms linked in SKILL.md.
