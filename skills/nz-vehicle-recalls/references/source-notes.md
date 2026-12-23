# NZTA public vehicle recalls

- Authentication: none
- Last verified: 2026-12-23
The [public grid](https://www.vehiclerecallsafety.nzta.govt.nz/Scripts/ItemView.js)
loads [one JSON array](https://admin.fuelsaver.govt.nz/GetRecalls.aspx?mode=nzta).
The 20-row pages are client-side. The CLI reads all rows, applies the
Safety Recall and status rules, and projects only the notice fields.
Contact fields and product identifiers are omitted. Source dates are
midnight strings without an offset. Use the date portion like the grid.

On 23 December 2026 the full array held 2,539 safety recall notices across
three statuses. Reject fewer rows, missing statuses, unexpected types or
pagination wrappers. This count floor catches short downloads but cannot
prove every notice is present. The 90-day freshness threshold is a local
guard against a frozen feed, independent of campaign completion.
Two notices lacked model lists and two had blank statements.

The [copyright notice](https://www.vehiclerecallsafety.nzta.govt.nz/Aboutthissite.html)
reserves all rights. The test sample retains the public field layout with
invented values and the three status labels.
