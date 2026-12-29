# Source notes

- Primary owner: Northern Territory Building Practitioners Board
- Primary source: https://www.ntlis.nt.gov.au/building-practitioners/index.jsp
- Data licence: Northern Territory Government copyright. Limited fair dealing exceptions.
- Declared outbound hosts: www.ntlis.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public GET search uses results.jsp with name or reg and an explicitly
empty status. The website defaults to ACTIVE. The all-status search can
return multiple registrations with the same numeric prefix. Check the
Records Found count before showing any rows. Name searches fold accents
and outer quotation marks, retaining internal apostrophes and hyphens
in ASCII because punctuation affects the Board's results. Only after a
verified zero for a hyphenated name, try spaces in place of hyphens once
and report the alternate search. The results
page does not repeat the search term. Verify the complete final query URL.
An unreadable row is named in the warning. No readable rows on a positive
count or an unconfirmed record selection after a skip exits 6.

Only a selected result is followed to result.jsp. Compare name, category
and status and require the exact registration number when supplied.
Allow the Board’s exact change from “Surname, Given names” to “Given names Surname”.
Keep the search spelling and order in the result.
Fail on an ACTIVE label outside all periods. A page template date is not a
registration update. Include scope text on detail records. Contact fields
and related parties are omitted.

The fixture uses the trimmed search and detail layout with invented company
and record identifiers. No individual or contact data is included.
