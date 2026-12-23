# Source notes

- Primary owner: Tauranga City Council and Rotorua Airport
- Primary source: https://airport.tauranga.govt.nz/parking/parking-rates
- Data licence: Tauranga City Council copyright and Rotorua Airport copyright. See per-page conditions.
- Declared outbound hosts: airport.tauranga.govt.nz, www.rotorua-airport.co.nz, www.tauranga.govt.nz (terms link)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The two airport pages are independent. Make one GET to the requested airport
without caching. No known update cadence. Tauranga publishes an as-at date.
Rotorua has no stated rate date. Its footer year does not date the prices.
The second rates page is https://www.rotorua-airport.co.nz/car-parking/.

Check ordered band labels and table widths, including Rotorua's blank
third column. Verify free periods and cap text before reporting prices.
Fixtures trim the markup and use sample dollar amounts. Tests expand the
repetitive intermediate Tauranga bands.

Exit 2 means invalid airport, 4 blocked or rate limited, 5 network failure,
6 unavailable, incomplete or changed page. No fallback prices.
