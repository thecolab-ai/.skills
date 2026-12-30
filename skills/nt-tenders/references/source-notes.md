# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://tendersonline.nt.gov.au/Tender/Search/Current
- Data licence: Copyright NT Government. No general reuse grant identified.
- Declared outbound hosts: tendersonline.nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

The portal search script uses GET /Tender/SearchResults/Current with page
(starting at 1) and size (20, the largest UI option). data-total-records
gives the unfiltered count. Read every page before local filtering. Reject
more than 200 records, changed totals, duplicate numbers or links, missing
cards or a changed page structure. Skip individually malformed cards including
unexpected time zones. Page counts include skipped cards. A miss with any
skipped cards fails verification. Descriptions come from the expandable
text on the same cards. Pages can change between
requests even if their totals stay constant. No list timestamp or update
cadence is published. Dates are day/month/year and times use a 12-hour clock.

The list uses separate labels and titles. A notice can be a request for
information. Retain the title and link, and avoid inferring what can be
submitted. Only the search cards are read. The fixture uses invented text
in trimmed card markup because reuse is restricted. See the portal Content
disclaimer and copyright links in SKILL.md.

On 26 December 2026 a GET with page=1, size=20 and
titleOrNumber=zzxqnorecords returned the empty results div in empty.html.
The unfiltered response had 38 notices over two pages.
