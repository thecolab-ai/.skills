# Source notes

- Primary owner: NSW Department of Primary Industries and Regional Development
- Primary source: https://map-v2.pivotanalytics.com.au/api/geojson/VR4G2?days=1
- Data licence: NSW copyright, third-party rights may apply
- Declared outbound hosts: map-v2.pivotanalytics.com.au, www.sharksmart.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

NSW SharkSmart embeds the Pivot Analytics map. Query only its public
VR4G2 one-day GeoJSON. No cache. Require the 40 distinct marker IDs
observed at verification, valid points and a complete unpaged response.
A marker count cannot establish how many receivers are operating.

Use the _notifications array. The numeric notifications field can be
one even for an empty array. Never generate a message from that count.
Reject other count discrepancies, missing arrays, unknown message
types and duplicate records. Require dated messages within the last
24 hours and preserve each original UTC timestamp.

No messages or invalid data uses exit 6. Input and match failures use 2,
missing timezone data 3, access blocks including rate limits 4, and
transport errors 5. Treat errors as unknown. The fixture trims a receiver
to the fields read here and replaces the notification text with an example.
