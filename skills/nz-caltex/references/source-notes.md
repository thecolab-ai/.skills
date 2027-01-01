# Source notes

- Primary owner: Z Energy Limited (Caltex NZ)
- Primary source: https://www.caltex.co.nz/find-a-station
- Data licence: No open reuse licence found
- Declared outbound hosts: www.caltex.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use one read-only GET of the public finder. Decode just the stations
array in the Locator component without executing scripts. No map calls.
The separate [sitemap](https://www.caltex.co.nz/sitemap.xml) includes links
absent from the locator, including one returning 404 when checked. A single
link can lead to different entries by type, so use the locator as the
inventory and identify entries by link plus station type. Do not use
detail pages to infer that a closure has ended.

On verification there were 159 entries including 52 truck stops. No
published total or paging. Check the end of the array, both categories,
unique pairs and a minimum of 145 entries to detect large losses.
An empty array fails the same check as any other short directory.
A smaller omission inside a valid array may escape detection. Update
cadence unknown. Use each last_edited with its offset and warn on selected listings older than 180 days. These are local
checks. There is no confirmation timestamp for individual amenities.

The locator stores phone, fuels and pay_at_pump_247 separately from
services. Keep fuel names as published. An empty phone or absent pump
flag is unknown. The source uses both Wanganui and Whanganui within
city and region labels. Preserve its spelling on each record.
The minimum count applies to raw entries. Skipped records are reported
for the whole directory before filtering and excluded from the newest edit.

Caltex credits Z Energy for use of Caltex brands under licence.
The [operator's terms](https://www.z.co.nz/terms-of-use) specify z.co.nz.
No separate locator reuse grant was found on the Caltex site. Fixtures
keep a reduced live HTML and JSON structure with invented stations,
coordinates, times and edits. The test substitutes a recent edit.
