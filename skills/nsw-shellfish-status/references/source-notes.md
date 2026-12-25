# Source notes

- Primary owner: NSW Food Authority
- Primary source: https://www.foodauthority.nsw.gov.au/industry/shellfish/status
- Data licence: Includes material © State of New South Wales through the NSW Food Authority, sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.
- Declared outbound hosts: www.foodauthority.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23


One GET retrieves the unfiltered list. The parser checks the number of
cards against the Open and Closed filter counts. Pagination, mismatched
totals or a missing publication date fail closed. Results keep the
Authority's order. Missing or withdrawn fields, unrecognised reasons
sections and duplicate references make the result partial. Check
`meta.skipped` for the affected positions. A reference identifies a
published record and may change with a new notice.

`latest_data` is the visible list update. The hidden UTC attributes
on the individual cards differed from the printed dates on inspection.
No UTC conversion is supplied for those labels. A page over 24 hours
old is marked partial. A zone date over 24 hours before the list update
is flagged separately. This is a local age check, never an expiry rule.
The fixture retains three published cards with whitespace condensed
and filter counts reduced to the sample.

A list with zero areas exits 6, because the page has no notice to confirm
it. It never means that harvesting is permitted. Exit 2 indicates bad input or no match in a fully
read list, 3 missing time zone data, 4 restricted access, 5 a fetch failure
and 6 unverifiable data, or no match when some areas could not be read.
