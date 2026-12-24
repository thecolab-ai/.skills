# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/greater-sydney-outer-metropolitan-bus-service-performance-data
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Resolve the XLSX from the CKAN package on every lookup, verify the resource and byte count and read the single BusData sheet. Month is an Excel 1900-system date. Column G marks the latest published month per region. H holds the source region code. The fields C and D are fractional shares, shown as percentages rounded to six decimal places. E and F are direct values. Keep the physical row number.

The November 2026 file had both December placeholders blank in columns B through G. Reject missing cells inside reported rows and exclude only wholly blank metric blocks following the latest release. Warn on a reporting lag over two months. The fixture retains the headings and final three rows per region from Transport for NSW under [CC BY 4.0](https://opendata.transport.nsw.gov.au/datalicence).
