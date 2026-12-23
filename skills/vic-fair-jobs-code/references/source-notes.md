# Source notes

- Primary owner: Victorian Department of Jobs, Skills, Industry and Regions
- Primary source: https://discover.data.vic.gov.au/dataset/fair-jobs-code-registers
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: discover.data.vic.gov.au, fjc-vic-gov.my.salesforce-sites.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

DataVic lists two public resources, downloadCertExport and
downloadApplicationExport on fjc-vic-gov.my.salesforce-sites.com.
Their exports have distinct headers. Read DD/MM/YYYY dates and check
the application sort field independently. Do not repair short ABNs.
The export has no page links, independent row total or guaranteed update
frequency. Transport framing and CSV checks cannot detect a complete
row omitted by the publisher. Thirty days is a local freshness warning.

The fixture selects public universities from the Department's CC BY 4.0
exports. Contract tests rebuild the CSVs offline. The smoke test also
checks a live name query. Exit 4 signals access restrictions, 5 network
errors and 6 changed or inconsistent data.
