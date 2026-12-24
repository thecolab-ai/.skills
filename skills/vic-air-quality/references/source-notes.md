# Source notes

- Primary owner: Environment Protection Authority Victoria
- Primary source: https://www.epa.vic.gov.au/check-air-and-water-quality
- Data licence: © Copyright State Government of Victoria, CC BY 4.0 with exclusions
- Declared outbound hosts: www.epa.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The EPA map uses two unpaged JSON arrays under /api/environment/air/.
The sites feed is updated hourly and forecasts daily. Each command reads
one entire response before applying a name filter. Counts refer to records
in that response. The service states no independent expected count.

The site category is healthAdvice. Each parameter and averaging period
has its own entry under parameters. Use those displayed averages and units.
The site summary can have different precision. Values are in µg/m³, ppb,
ppm or km as given by EPA. No data rows may omit averageValue and unit.
Their timestamps may describe the reporting hour even for a missing rolling
average. The forecast command returns the published category by region.
latest_data is the latest returned observation end or forecast start in UTC.

Exit codes are 2 for invalid input or no match, 4 blocked or rate limited,
5 unavailable and 6 for unverifiable data. The test extract retains two sites
with the same name, a sensor missing its hourly value and two forecasts.

EPA Victoria requests at least two seconds between calls in robots.txt.
