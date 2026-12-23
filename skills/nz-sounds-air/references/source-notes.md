# Source notes

- Primary owner: Sounds Air
- Primary source: https://www.soundsair.com/scheduled-flights/
- Data licence: Copyright Sounds Air
- Declared outbound hosts: www.soundsair.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the three public routes on /scheduled-flights/, the four panels on
/travel-Information/airport-guides/ or the local marker data embedded in
/travel-Information/picton-shuttle/. Ignore repeated navigation cards and
blank fare placeholders. The airport panel's address can include a gate.

The shuttle page uses latitude then longitude for its map constructor.
Parse the literal rows as text, check names against popups and require
at least the observed 14 points around Picton. No script execution or
external map service request. Fixtures use sample names, times and prices.
No reliable page date or update schedule was found. All output is guide
information. Invalid arguments exit 2, blocks 4, connection failures 5
and incomplete or unexpected structures 6.
