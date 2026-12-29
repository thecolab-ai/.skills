# Source notes

- Primary owner: Australian Business Register, Australian Taxation Office
- Primary source: https://superfundlookup.gov.au/Tools/DownloadUsiList
- Data licence: No open reuse licence identified. See Super Fund Lookup disclaimer.
- Declared outbound hosts: superfundlookup.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The public layout page provides a daily scheduled download at
https://superfundlookup.gov.au/Tools/DownloadUsiList?download=usi.
The headings and dash line delimit seven fixed-width fields starting at
columns 1, 13, 214, 235, 436, 461 and 472. Observed lines have 481
characters before line endings. Preserve padding until after splitting.

Require a matching footer count and distinct USIs. Skip individual malformed
lines, identifying the line number and USI column where available. Require
intact dates and Y or N on each returned product.
The report gives no time zone. Warn on a run date over two days behind UTC
and reject one more than one day ahead as a local freshness check. Invalid inputs and
no matches exit 2, access blocks 4, network failures 5 and changed
extracts 6. The fixture retains the report structure with invented names,
identifiers and a reduced row count.

The [robots rules](https://superfundlookup.gov.au/robots.txt) restrict named
agents and specify reference use and no AI training. The service publishes
the scheduled download for SuperStream readiness. See the disclaimer in
SKILL.md before reuse.

A complete extract with a matching zero footer returns an empty first page with a warning. A blank or incomplete download exits 6. Unmatched filters in a populated report and offsets past the end still exit 2.
