# Source notes

- Primary owner: Murray–Darling Basin Authority
- Primary source: https://riverdata.mdba.gov.au/list-view
- Data licence: © Murray–Darling Basin Authority, River Murray Data. CC BY 4.0 unless otherwise stated.
- Declared outbound hosts: riverdata.mdba.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23


[About the data](https://riverdata.mdba.gov.au/about-data) describes hourly
updates and gauge datums. Storage and weir heights and the Peechelba,
Echuca Wharf, Swan Hill and Murray Bridge gauges use Australian Height
Datum. Other gauges generally use local references. The individual datum
is not printed in each list row.

A single GET reads the site table. Per-field UTC timestamps must agree
with the visible eastern Australian time (Australia/Sydney including DST).
The CLI groups ages at 24 and 72 hours and withholds future readings.
The gate summary carries no timestamp. A skipped site or unusable
measurement anywhere on the page marks the answer partial, even when
filtered. Total counts source rows, matched counts returned sites.
Unexpected pagination or no usable rows fails closed.

Exit codes are 2 for bad input or no match without skipped sites, 3 for missing timezone data,
4 for access restrictions, 5 for fetch errors and 6 for unverifiable data.
The fixture trims the table to three sites and omits unrelated markup.

A search with no match and skipped sites exits 6.
