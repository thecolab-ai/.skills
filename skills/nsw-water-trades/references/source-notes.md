# Source notes

- Primary owner: WaterNSW
- Primary source: https://waterinsights.waternsw.com.au/api/water-source/v2
- Data licence: © State of New South Wales through WaterNSW
- Declared outbound hosts: waterinsights.waternsw.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

© State of New South Wales through WaterNSW

[WaterInsights](https://waterinsights.waternsw.com.au/) publishes a
water-source v2 directory. The skill retains the 15 named regulated river IDs (REG)
verified on 23 December 2026. Resolve one locally and
query its trades with startDate and endDate set to the same YYYY-MM.
The first day is a month label. The trading display divides average_price
by 100 for dollars. Its notes define commercial VWAP and attribute trades
to the month of application. Preserve decimal precision when converting.
The published zero price placeholder displays as unavailable.

One response covers the selected month. The service supplies neither
a page count nor a separate list of expected categories. Categories and
zones may differ from month to month. Check system, month, unique
market/category/zone combinations, quantity units and commercial data.
Blank, malformed and refused responses fail. Keep valid rows alongside
named record errors. A conflicting month or duplicate market key
invalidates the response. Additional counts and volumes are copied as
published and never enter commercial VWAP. The fixture keeps one month
of Murray trading figures. Directory changes can require a roster update.
Malformed additional figures are marked unknown individually. Duplicate
checks include rows with unreadable prices and normalise zone labels.

HTTP 204 for the requested source and month means no trades listed.
Trading activity remains unknown. An empty category beside readable
categories marks coverage partial. Report the note with any matches.
A miss on partial data, a blank HTTP 200, a response containing only
empty arrays or a mismatched destination exits 6.
The same endpoint with a trailing slash or reordered query parameters
is equivalent. The host, source and both month parameters must match.

The empty fixture records the status, URL and empty body for Richmond
(15324) in November 2026. Murrumbidgee in January 2000 also returned
HTTP 204. Both were checked on 26 December 2026.
