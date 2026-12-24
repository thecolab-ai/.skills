# Source notes

- Primary owner: Environment Canterbury
- Primary source: https://www.ecan.govt.nz/data/well-search
- Data licence: Personal, informational and non-commercial purposes only unless authorised in writing.
- Declared outbound hosts: www.ecan.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the Download water level data CSV under Water Level Graphs. This
single download provides dates, signs and measurement types. The full
record uses the measuring point. The separate twelve-month graph uses
ground level. The CLI does not access the graphs or owner information.

Dates have no times. Age uses the calendar date in Pacific/Auckland.
Sampling varies by well. Stale means over 45 days old here, not a council
classification. `latest_data` is the newest usable reading date.

`total` counts all nonblank CSV data rows before omissions and the local
limit. Recorded observations can make that count higher than the website
summary. Keep same-day readings in file order. The file has no checksum
or independent row count. The client caps it at 4 MB and checks declared
length. A source omission at a row boundary may be undetectable.

Well numbers must use one or two letters, two digits, a slash and one to
six digits. A header without readings or an invalid request exits 2.
Blocked or failed downloads exit 4 or 5. Changed headers, a different
well or no usable rows in a nonempty file exit 6. Malformed or future
observations are listed by CSV line in `omitted_lines`. The fixture
preserves the layout with invented values.
