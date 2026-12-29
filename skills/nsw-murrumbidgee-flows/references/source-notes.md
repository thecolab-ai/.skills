# Source notes

- Primary owner: WaterNSW
- Primary source: https://waterinsights.waternsw.com.au/api/water-source/v2/11982/river-flow-rate
- Data licence: © State of New South Wales through WaterNSW
- Declared outbound hosts: waterinsights.waternsw.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

© State of New South Wales through WaterNSW

[WaterInsights](https://waterinsights.waternsw.com.au/) uses the public
water-source v2 river-flow-rate endpoint for reach shading. Its flow-rate
map legend gives ML/d. The feed supplies dates only. Flag any entry older
than yesterday in Australia/Sydney as stale. The newest returned date
appears in metadata and each row keeps its own date.

This lookup covers the Murrumbidgee regulated system (11982). The map
lists 27 reach IDs without pagination or an upstream total. Verify the
roster and fields before filtering. Reject a changed roster size,
unrecognised or repeated IDs, redirects and partial-data misses. Flag
individual missing IDs, bad rates and invalid dates as skipped. For matching
only, pair Carrathoo with Carrathool, Gogeldri with Gogeldrie, and
Puckawidegee with Puckawidgee. Keep the original text. The fixture retains
three entries. This feed is separate from the subscriber gauge API.
