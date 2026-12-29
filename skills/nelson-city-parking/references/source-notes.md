# Source notes

- Primary owner: Nelson City Council
- Primary source: https://www.nelson.govt.nz/4infrastructure/3transport/parking/carparks-and-pay-by-plate-meters
- Data licence: No open reuse licence found.
- Declared outbound hosts: www.nelson.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read-only GET. Match Public Carparks headings to the table immediately
following each. Compare the hourly fee to the FAQ. Preserve any introductory
promotion separately. The global alert has its own timestamp. Only use
data-last-modified on the HTML root, leaving latest_data null when absent.
The FAQ supplies app charges. The licence-to-occupy list under Other
locations is separate from the free all-day list.
An unrecognisable table is reported as skipped. Structural changes or no usable
tables fail. The fixture uses synthetic counts, labels and fee examples in the
observed markup due to https://www.nelson.govt.nz/terms-conditions/copyright.

Nelson City Council robots.txt allows this page and asks for seven seconds between requests.
