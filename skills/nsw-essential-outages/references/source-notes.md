# Source notes

- Primary owner: Essential Energy
- Primary source: https://www.essentialenergy.com.au/outages-and-faults/power-outages
- Data licence: © Essential Energy. General information only. No open licence identified.
- Declared outbound hosts: www.essentialenergy.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public map loads the [Current array](https://www.essentialenergy.com.au/api/outagedata/current) or [Future array](https://www.essentialenergy.com.au/api/outagedata/future) plus [marker labels](https://www.essentialenergy.com.au/Assets/kmz/cache/locations-api.txt) by GET. It groups requests into two-minute cache windows using the v parameter. The lookup makes one request per resource and stores no local copy. No keys, registration, third-party geocoding or separate data-sharing service. Robots rules did not disallow these paths when checked. The public page intermittently returned 403 from a cloud server.

The map uses the mean position of an incident's points for its marker. Match the rounded latitude and longitude against the map's own locality file. Do not output point coordinates or look up individual premises. Labels can be absent, outdated or approximate. Include all feed records in the total, even records that cannot be pinned. No paging or upstream total is provided. An empty array is unverified and leaves supply unknown (exit 6). A changed layout, a redirect or no usable records fails the lookup. Skip invalid records, repeated copies and both versions of a conflicting ID. Name incidents by row and ID when available, and bad locality lines by number to keep coordinates private. The total counts raw incidents, while label coverage and newest update use valid incidents. A partial response flags incomplete coverage.

Convert offset-aware incident timestamps to NSW time with daylight saving. The local three-hour freshness check applies to Current only. For Future, preserve the provider’s classification and flag elapsed starts, ends and estimates. The site uses estimatedRestoreTime for current incidents. Preserve endTime separately even when it has passed.

The [disclaimer](https://www.essentialenergy.com.au/outages-and-faults/outage-disclaimer) links the provider's separate API access process. The fixture mimics the public shape with synthetic incidents, positions and locality text. No private addresses or live premises coordinates are bundled.

If skipped records or missing labels could hide the only match, the search exits 6.
