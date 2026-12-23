# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/park-designated-sites-for-bookings
- Data licence: © Brisbane City Council, CC BY 4.0 with exceptions
- Declared outbound hosts: data.brisbane.qld.gov.au, www.brisbane.qld.gov.au (comparison link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the catalogue and a full selected-column JSON export. Require the
export length to match the catalogue count and check equipment IDs. Skip every row
sharing an ID, even if filters would only select one of them.
`total` covers the dataset. `returned` counts the filtered sites.
Use `geo_point_2d` in longitude, latitude order for each site.
Missing optional values are listed in `unknown`. A missing point prevents
spatial matching. No data refresh interval is promised. Flag processing
dates older than 180 days. `latest_data` is the processing timestamp.
`dataset_modified` may reflect metadata edits alone.

On 23 December 2026 UTC, Council’s Kangaroo Point park page listed 54
people for the Open Air Amphitheatre and the dataset listed 55. Captain
Burke Park was on the page but absent from the export. The skill reports
the dataset as published, without reconciling individual park pages.

The fixture contains two Pallara records and City Skyline Outlook, with
trimmed metadata and the record count adjusted to the sample. © Brisbane
City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
