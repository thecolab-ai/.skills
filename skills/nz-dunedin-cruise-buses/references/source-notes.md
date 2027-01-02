# Source notes

- Primary owner: Otago Regional Council
- Primary source: https://www.orc.govt.nz/orbus/travel-with-us/using-the-bus/cruise-ships
- Data licence: © Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement
- Declared outbound hosts: www.orc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

The index links to one page for each published month, `…/cruise-ships/<month>-<year>-route-14-extra-buses`. On
30 December 2026 these were December 2026 (updated 1 November), January 2027 (updated 1 December) and February 2027
(updated 22 December). The season runs from 21 October 2026 to 16 April 2027. Past months leave the index.

## Table

Four columns: date, vessel, `Port Chalmers to City`, `City to Port Chalmers`.

- Merged cells mean that two ships share one set of buses. They come back as one record with two ships.
- An asterisk after a ship name marks a day the council expects to be its busiest.
- `No extra buses needed for this visit` is kept as `extra_buses: false`.
- A row with an unreadable date or time is skipped, named and counted. A date outside the page's month is treated
  the same way.

## Known oddity

On 30 December 2026 the council lists the extra buses against Coral Adventurer, a small ship, and says none are needed for
Norwegian Spirit, a large one. The table may have the two swapped. The skill returns it as published, so check
every visit on a date.
