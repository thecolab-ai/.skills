# WaterConnect allocation trade summary

- Authentication: none
- Last verified: 2026-12-23
- Dashboard: https://apps.waterconnect.sa.gov.au/dewcharts/water-trades-allocation-charts.html
- Public table: https://apps.waterconnect.sa.gov.au/dewnrchartsservice/data.ashx?view=598C4010-29BD-456A-AE37-CA50DD9EC53C

The dashboard's TradeTable.js reads one complete JSON array. Its view ID
also identifies the public CSV export. The water year field yy is the final
two digits of the July start year. For example, 25 covers July 2025 through
June 2026. A season has 18 metric rows including headings. Verify all IDs
and labels, the month columns, the three components of monthly trade counts
and the published season total count. Volume entries are rounded separately.
Use the published values for total volume, net into, median and VWAP.

Only months that have begun are returned. The current month is partial,
including on its last day. Use Australia/Adelaide including daylight saving
for the month boundary and UTC for retrieval. The feed fills future months
with zeros. Withhold prices reported as zero and flag no-activity months
as unknown, since missing data can look the same. Fail when all selected
months are unknown or the current season has no reported activity in this
month or the preceding one. In July this requires July activity.

The fixture is a one-season extract of the December 2026 feed, attributed
to South Australian Department for Environment and Water, WaterConnect
(CC BY 4.0). Run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` live. JSON uses scripts/provenance.py.
Exit 2 indicates bad input, 3 missing time zone, 4 blocked, 5 network
failure and 6 changed, stale or unavailable data.
