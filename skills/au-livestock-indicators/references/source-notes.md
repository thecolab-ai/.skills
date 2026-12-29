# Source notes

- Primary owner: Meat & Livestock Australia Limited
- Primary source: https://api-mlastatistics.mla.com.au/indicator
- Data licence: MLA Market Reports, Data and Information Terms of Use
- Declared outbound hosts: api-mlastatistics.mla.com.au, www.mla.com.au (licence URL only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The [MLA Statistics API](https://www.mla.com.au/prices-markets/statistics/api/)
publishes unauthenticated GETs. Resolve IDs with /indicator and /saleyard.
Reports 5 and 6 supply overall and individual yard indicators respectively.
MLA documents daily updates at midnight AEST. The skill flags observations
over three days old, including requested historical observations. It
cannot determine when an unchanged value was last traded.

A single indicator for one scope needs at most 14 daily records, under
the documented 100-row page size. Require the number of records to match
the reported total, including the yard directory which returned 107 in
one response. The indicator directory has no declared count. Exclude
unverified directory rows, duplicate dates, mislabelled days, missing prices
and unfamiliar units. Count skipped records and fail if no observation in
a non-empty report can be verified. Refusals, throttling
or incomplete results return errors. Avoid bulk queries. API robots.txt
returned 403, so its rules could not be verified.

Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au

The fixture trims the two directories and both reports, adjusting record
counts. See [MLA data terms](https://www.mla.com.au/general/Terms-and-conditions/data-and-information/).
MLA may revise the data or revoke the licence. Retain all notices.

The empty fixture is the report for indicator 0 on 1900-01-01. A verified empty price report exits 0 with `results: []`. Unreadable data still exits 6.
