# Marlborough bus layers

- Stops: <https://services1.arcgis.com/7lDgNNvi1loJ2Vtt/arcgis/rest/services/Bus_Stops/FeatureServer/5>
- Lines: <https://services1.arcgis.com/7lDgNNvi1loJ2Vtt/arcgis/rest/services/Bus_Routes/FeatureServer/4>
- Timetable page (linked, never fetched): <https://www.marlborough.govt.nz/services/bus-services/bus-routes-in-marlborough>
- Authentication: none. Last verified: 2026-12-30
- Terms: CC BY 4.0 on both items.

On 30 December 2026 there were 46 stops and 7 lines (North 1, South 1, Picton 5). All were read.

- **Times are left out on purpose.** The council publishes them only as a PDF on its website, which refused the machine this was built on (403, and empty pages before that). A timetable that could not be checked live is not offered.
- Routes on a stop are joined with a slash, such as "North/South/Picton-Blenheim". They are split into a list. The line layer calls the same route "Picton".
- Two stops (Blenheim Library and 165 Hospital Rd) hold the placeholder town "Default Class Value" and no stop number. Both are returned as null.
- `Id` is the stop number. It repeats between routes, so `OBJECTID` is used to page.
- Editor and creator fields are never requested.

The fixture holds 15 real stops and all the lines, with each line cut to three points. No personal data.
