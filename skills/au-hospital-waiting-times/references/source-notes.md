# Source notes

- Primary owner: Australian Institute of Health and Welfare
- Primary source: https://myhospitalsapi.aihw.gov.au/api/v1/reporting-units
- Data licence: See the MyHospitals API notice and AIHW copyright links in SKILL.md
- Declared outbound hosts: myhospitalsapi.aihw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The reporting-units endpoint with reporting_unit_type_code=H returns
the unpaged directory with a state mapping for each hospital. The
flat-formatted-data-extract endpoint filters by hospital code, measure
and one financial year. MYH-ES / MYH0009 gives medians. MYH-ED-WAITS /
MYH0010 gives percentages by triage category. The API caps extracts at
1,000 records. Require a first page containing every advertised result
before filtering. Conflicting hospital, period or measure fails the extract.
Skip unreadable records, invalid units and repeated codes with a warning.
Use formatted_peer_value only with peer_group_name and the expected units.

The annual indicators use the end of the source period. The 400-day
maximum age applies to the API upload, allowing for annual release cycles.
The December 2026 release included 2025–26 figures. Compared both
measures with the numeric flat-data-extract endpoint. Fixtures trim
the AIHW records and adjust counts to the sample. Retain the source
credit and see SKILL.md for licence details.
