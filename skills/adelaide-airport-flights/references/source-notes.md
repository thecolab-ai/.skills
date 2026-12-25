# Source notes

- Primary owner: Adelaide Airport Ltd
- Primary source: https://adelaideairport.com.au/flight-information/
- Data licence: AAL copyright. Personal, educational or therapeutic use with acknowledgement. Commercial use requires prior written consent.
- Declared outbound hosts: adelaideairport.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public flight information layout requests /api/flight-information/filtered-flights
with direction A or D, flightType D or I, timeframe and blank city, airline and
searchTerms. The page renders the returned array without pagination. Validate
each row before local filtering. The source supplies no independent count or
update cadence. A single missing flight cannot be distinguished from omission.

Use the board's flightNumberWithAirlineCode, status1, gateNumber and the
scheduledDate and estimatedDate wall times. Ignore internal statuses and
actualDate. Blank values and year-one estimate placeholders are unknown.
Use fromName and fromName2 on arrivals, toName and toName2 on departures.
Require the board date and scheduled date to agree with Australia/Adelaide
at retrieval. Reject duplicates, implausible estimate dates and mixed boards.

The fixture uses the observed fields with fictional data due to the airport's
[copyright restrictions](https://adelaideairport.com.au/terms/copyright/).
