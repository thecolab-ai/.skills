# Source notes

- Primary owner: Saleyards Australia Limited
- Primary source: https://saleyardsaustralia.com.au/my-calendar/
- Data licence: All rights reserved
- Declared outbound hosts: saleyardsaustralia.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Query my-calendar/ with month and yr. The unfiltered landing page can
instead show a short list of future events. Require a matching month title.
For grids, verify one cell for every requested date and agreement between
day counts and cards, ignoring adjacent months. For lists, verify the monthly
container and its ordered, nonempty date groups. The list omits dates without
events and provides no independent event counts. Match the livestock category and compare
the visible time and title with the detailed card. Retain the occurrence
ID even for event links without an ID. Read the end time from the displayed
end-time element and combine both street address lines when present.
The recurring field reflects the calendar's recurring or nonrecurring
class. Null means neither marker was supplied. No dates are extrapolated.

The visible date is authoritative for this lookup. The time tag can
contain an invalid offset such as +36000:00. No reliable time zone or
publication timestamp is available. The past_month flag compares the
requested calendar month to the current UTC month only.

The fixture keeps trimmed calendar structure and field names, replacing
sale details and IDs with fictional examples because reuse is restricted.
