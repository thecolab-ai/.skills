# Source notes

- Primary owner: New Zealand Nurses Organisation
- Primary source: https://www.nzno.org.nz/groups/te_whatu_ora
- Data licence: Copyright NZNO. No open licence identified.
- Declared outbound hosts: www.nzno.org.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

GET the Te Whatu Ora group page, then the collective agreement PDF
linked there (WEB V2). No paging. The terms change by negotiation.
Check the link and NZ agreement dates on each request. Page 14 lists
three dated salary columns. The definitions section describes salary
as yearly when defining ordinary time hourly pay.

This parser is specific to the tagged PDF, object 1270. It checks
the clause headings and effective date cells, then reads each step
using both the paragraph tags and clipping rectangles. A damaged step
is skipped with a partial warning. A missing requested step, changed
edition, expired term or unreadable table gives exit 6. Invalid inputs
give 2, refusals and rate limits 4, other network failures 5.

The fixture trims the tag numbers, positions and text operators from
page 14 to two rows per scale. Amounts and footnote text are synthetic.
NZNO states copyright in the source page footer. No open licence found.
