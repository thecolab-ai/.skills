# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi (NZTA)
- Primary source: https://opendata-nzta.opendata.arcgis.com/
- Declared outbound hosts: opendata-nzta.opendata.arcgis.com (catalogue link only), www.arcgis.com, services.arcgis.com
- Authentication: none
- Last verified: 2026-12-22

| Dataset | Item page | Licence as stated |
|---|---|---|
| Motor Vehicle Register | https://www.arcgis.com/home/item.html?id=7b4df667d5014f1a93e6050b31d18407 | CC-BY 4.0 International |
| Road User Charges - Monthly Summary | https://www.arcgis.com/home/item.html?id=8a0e6bca43514c9eb0155cdbf4bc18ab | NZTA CC-BY 4.0, with attribution |
| Driver Licence Holders | https://www.arcgis.com/home/item.html?id=1df7058b09674aa6b8c65650a1fe057b | Creative Commons Attribution 4.0 International |
| Driver licence pass rates | https://www.arcgis.com/home/item.html?id=2fad14e7f21f436f97daf6aa427f2bc0 | Creative Commons Attribution 4.0 International |

## How it reads the data

Service names go stale: `MVR_Mar26` held data to November 2026. The CLI looks up each
service by item ID, checks that the address is NZTA's, checks the columns it needs, and
takes the date from the data. A missing column is an error (exit 6).

Every query uses ArcGIS `outStatistics`. The published register also has the first 11
characters of the VIN, a chassis fragment, engine number, postcode and free-text model codes.
None is in the CLI's column list, so none can be filtered on, grouped by or returned.
Each output row is rebuilt from requested names, so an extra column from the server is dropped.

Register breakdowns omit groups under five vehicles. This is this skill's rule, not NZTA's.
It also keeps hand-typed makes and models of one-off trailers out of the output. A plain
total for filters you supply is exact, even when it is small.

The server precomputes some single-column answers (under a second). Other filters scan the
table: 14 to 48 seconds when tested, then fast on repeat. Timeout is 60 seconds per request
rather than the usual 10. Totals are complete only when the server does not report hitting
its 2,000-group cap; past that, the CLI asks for the largest groups and a separate total.

## Meanings

- Register: "accurate up to the end of the previous month". Council is the owner's latest
  physical address. Vehicles of people with a confidential listing are left out by NZTA.
  Makes and models are typed by hand and may contain errors. `RE-REG` and `SCRATCH` are
  shown as published; the item page does not define them.
- RUC: distance bought less any overlap, and dollars. Fully refunded purchases disappear.
  Trailers have no fuel. The table covers up to five years.
- Licence holders: a count of people on 1 July each year, by class. The table's years add up
  to over 60 million, so the CLI always picks one year. Gisborne, Tasman, West Coast and Chatham Islands are in
  "Misc" for privacy. Someone living overseas can still be counted.
- Pass rates: tests, not people. Terminated tests count as fails. Includes manual re-sits.
  The CLI recomputes rates from the counts instead of averaging the source's rates.

`tests/fixtures/source-sample.json` holds trimmed real item, service and column
descriptions. All vehicle rows in the tests are synthetic.
