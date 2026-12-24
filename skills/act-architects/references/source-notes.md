# Source notes

- Primary source: https://www.data.act.gov.au/d/5gye-c7hr
- Authentication: none
- Last verified: 2026-12-23

[Access Canberra metadata](https://www.data.act.gov.au/api/views/5gye-c7hr)
states the daily update frequency and reuse licence. The CLI checks
the bounded Socrata download against a separate live row count (the metadata column totals can lag).
Future updates fail. Updates over 48 hours old carry a warning. All filters run locally.
Names and numbers in the three sample records have been replaced.

Invalid filters, or no match in a populated register, exit 2. A verified empty
register exits 0 with no results and a note that registration is unknown.
Missing zone data exits 3, access limits 4,
network errors 5 and unverifiable data 6. Duplicate registration numbers
are withheld. Skipped positions are one-based in source order. Past expiry
dates remain visible with a warning and partial coverage.

The ACT data portal’s robots.txt asks for one second between requests.
