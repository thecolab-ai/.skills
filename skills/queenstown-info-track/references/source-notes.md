# Info & Track timetable

- Authentication: none
- Last verified: 2026-12-23

One GET of the [timetable](https://www.infotrack.co.nz/timetable/) reads
the full HTML schedule. Each expandable panel names the origin and contains
one table. Preserve numbered service slots and the adult/child order.
The fixture selects factual rows with markers at either end of the time
pair and an example stopover. Retain the operator credit and source URL.

The operator supplies a validity end date, used as `latest_data` and
`valid_until`. It does not specify a start date or refresh cycle.
Reject the timetable after the printed date in Pacific/Auckland. On the
boundary date report the source wording without inferring operation.
A changed column heading invalidates its table. Bad or repeated rows
are withheld. No pagination or booking service access.

Exit 2 indicates invalid input or no match. Exit 4 means blocked or
rate limited, 5 unavailable and 6 changed or unverifiable data. An expired timetable carries a warning.
