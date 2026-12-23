# Source notes

- Primary owner: Australian Securities and Investments Commission
- Primary source: https://data.gov.au/data/dataset/asic-business-names
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The package's dated update sets a weekly Wednesday schedule. The CLI
reads the as-at minute in the CSV description as `latest_data` (zone
unspecified) and reports retrieval in UTC. It rejects dates over ten days old
or more than one day ahead of UTC. The DataStore may lag a refresh. The
CSV must be marked complete and active. Results are ordered by DataStore
row ID within the snapshot and checked against the exact total.

ASIC's [data dictionary](https://data.gov.au/data/dataset/bc515135-4bb6-4d50-957a-3713709a76d3/resource/d8b7d013-6904-4e9a-9c18-1e3e63320c6c/download/business-names-dataset-help-file.pdf)
specifies DD/MM/YYYY. In the 23 December 2026 extract the first CSV row
showed 09/05/2013 while DataStore returned 2013-09-05. Exclude both typed
date columns. Renewal dates were removed in April 2025.

The fixture contains two selected rows from ASIC's CC BY 3.0 AU dataset.
