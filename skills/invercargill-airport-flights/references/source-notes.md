# Source notes

- Authentication: none
- Last verified: 2026-12-27

[Invercargill Airport](https://invercargillairport.co.nz/flight-information/)
publishes two HTML tables under Air New Zealand. One public request, no
login or pagination. The separate Stewart Island Flights section is outside
this lookup. Article publication and modification dates refer to the web
page. Neither dates the flights.

`scripts/cli.py` returns the provenance envelope from `scripts/provenance.py`.
Each result is one displayed row. The airport at the other end is the
destination for departures and the origin for arrivals. The first number
is the operating flight. Smaller numbers below it are codeshares.
`time_display` keeps the clock text in source order. The board marks a
change with paired `time-strike` and `time-delay` spans. Otherwise
`time_struck` and `time_revised` are null. Ambiguous pairs are skipped.
`meta.counts` precedes local filtering. `total` counts returned rows.
`paging_complete` covers the two displayed tables only. Check
`unknown_directions` for empty tables. `flight_date` is null.

Invalid filters and absent matches on populated boards exit 2, access refusals and rate
limits 4, network failures 5 and changed or unreadable boards 6.
Use Python 3 to run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for a fixture check and one live request.
The fixture trims the airport's markup to two factual rows.

An explicit “No more flights scheduled” can give zero rows. The note identifies these tables and any unreadable rows excluded from counts.

On 26 December 2026 the direct page showed both directions populated. The indexed [airport departure table](https://invercargillairport.co.nz/flight-information/) displayed the five-column end-of-service message saved in no-more-flights.txt. The test uses that text in the existing spanning cell. A bare table body has no confirmed meaning.
