# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/brisbane-parking-meters/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read [metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/brisbane-parking-meters)
and its /exports/json endpoint. Verify the licence, publisher, full
record count and unique meter numbers. Filter and limit locally.
The sample trims the export to four meters with adjusted count.
latest_data is data_processed. Flag copies over 30 days old.

The source can list a weekday rate even where only evening or weekend
payment hours appear. Preserve the fields independently. A restrictions
label of NONE differs from null. Never derive a tariff from a nearby meter.
Exit 2 covers no matches or invalid filters, 4 blocked requests or rate
limits, 5 network failures and 6 malformed or incomplete data.
