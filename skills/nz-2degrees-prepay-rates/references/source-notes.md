# Source notes

- Primary owner: 2degrees
- Primary source: https://www.2degrees.nz/termsofuse/personal/plan-terms/prepay-plan-terms
- Data licence: 2degrees copyright, own non-commercial use only without written permission
- Declared outbound hosts: www.2degrees.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public page holds the entire standard rates table. Read the GST header
and service and rate cells together. Preserve free and no-charge labels.
Only section 5 gives standard charges. The plan tables above it are outside
scope. The fixture uses trimmed table markup with illustrative rates,
dates and conditions. Do not redistribute published tables.

Article changes have no fixed schedule. Require the displayed update date
to agree with the date part of the time element. Flag updates older than a
year. The start date refers to the plan terms overall. The CLI reports
the table total and returned count. There is no paging.

Invalid input or an unmatched search of a complete table exits 2. Access refusals
and rate limits exit 4, network failures 5 and changed terms or an unverifiable
search 6. An isolated invalid charge is skipped with its service name. A blank
name is reported by position without inferring the service from its neighbours.

The exclusions in the 2degrees robots.txt do not cover the public prepay terms.
