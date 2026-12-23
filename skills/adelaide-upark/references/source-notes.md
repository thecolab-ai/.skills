# Source notes

- Primary owner: City of Adelaide
- Primary source: https://www.upark.com.au/upark-adapter/carpark-data.json
- Data licence: City of Adelaide space reports CC BY 4.0. Map reuse terms unknown.
- Declared outbound hosts: www.upark.com.au,s3.ap-southeast-2.amazonaws.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[UPark](https://www.upark.com.au/) uses the JSON feed for locations and space counts. Its counts lack times and differed from the separately published XML. Use the JSON only for park identification and latitude/longitude. Respect the 15-second crawl delay on the UPark host between lookups.

The [SA data catalogue](https://data.sa.gov.au/data/api/3/action/package_show?id=upark-car-parks-available-spaces) lists ten XML resources. The CLI pairs each verified location ID and short name with its published resource and checks the XML car park label. It stops on missing known IDs, mismatches, malformed reports and network failures. Other locations have unknown counts. Reports carry a local-looking time only. The 15-minute clock window is a conservative CLI check across midnight, not a publisher freshness guarantee.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one park. The XML fixture trims a City of Adelaide Rundle Street report (CC BY 4.0). The location fixture uses representative fields and synthetic coordinates. Output and spatial filters use `scripts/provenance.py`.
