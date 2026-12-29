# Source notes

- Primary owner: Gisborne District Council
- Primary source: https://www.gdc.govt.nz/services/recycling-and-rubbish/transfer-stations
- Data licence: Council copyright, restricted reuse
- Declared outbound hosts: www.gdc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the transfer station page. Read only the rural tables and
sticker terms. The load table uses header cells for its first category.
Preserve separate lines for extra days, restrictions and holiday closures.
The source periodically lists a split digit in Waiapu's Saturday hours.
Keep the original time and flag the line. No published refresh cadence.
Warn on updates over a year old and reject future dates.

The fixture keeps two stations, the load bands and recommended prices
with shortened surrounding text. The visitor and half-sticker answers
retain the council's direct answer and first qualifying sentence.
Repeated station names and incomplete rows are named and flagged partial
when the table structure remains identifiable. Exit 2 for a verified miss or
bad input, 4 for blocks and rate limits, 5 for network failure and 6 for
unverifiable content.

Council robots.txt excludes search and system paths. This lookup reads the published page directly.
