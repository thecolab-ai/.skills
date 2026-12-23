# Hospital certification downloads

- Primary source: https://www.health.govt.nz/regulation-legislation/certification-of-health-care-services/certified-providers/public-hospitals
- Authentication: none
- Last verified: 2026-12-23

Use the download links on www.health.govt.nz for
[public](https://www.health.govt.nz/system/files/LegalEntitySummaryPublicHospital.csv)
or [private](https://www.health.govt.nz/system/files/LegalEntitySummaryNGOHospital.csv)
hospitals. These are separate from the aged-care CSV. Files are UTF-8 with
spaces in some column names and an empty final column. The fixtures retain
two complete records per file. Use the premises address for location.
The legal entity may have a different address.

Use Certificate/License End Date (day-month-year) for each row.
No register update date or refresh cadence is stated in the files. A complete
download may still omit a facility. The parser checks row widths, service type,
required fields, duplicate names and the final newline. The source supplies
no way to detect a file cut cleanly at a row boundary.

Input errors or no match exit 2, refusals or rate limits 4, network failures 5
and malformed downloads 6. No match leaves the facility's status unknown.
