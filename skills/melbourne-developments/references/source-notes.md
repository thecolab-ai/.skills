# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/development-activity-monitor/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The Explore v2.1 catalogue supplies records_count and data_processed. Check
the selected-column JSON export against that count and unique development
keys before filtering. The processing date is shared by the export. There is
no per-project inspection date or guaranteed update schedule here. Four
trimmed City records are included for tests under CC BY 4.0.

[City methodology, May 2016](https://data.melbourne.vic.gov.au/api/datasets/1.0/development-activity-monitor/attachments/dam_info_dam_may_2016_meta_data_info_pdf/)
explains size thresholds, changes to building-level reporting, different
collection start dates and multiple proposals. Keep data_format for context.
Treat the placeholder planning application "0" as unknown. The current
catalogue describes student_accommodation_units as student beds,
hotels_serviced_apartments as combined hotel rooms and serviced apartments,
and office_flr and retail_flr as net lettable square metres.

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.
