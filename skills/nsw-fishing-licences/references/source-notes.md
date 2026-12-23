# Source notes

- Primary owner: NSW Government
- Primary source: https://www.nsw.gov.au/regional-and-primary-industries/fishing/recreational-fishing-fee
- Data licence: CC BY 4.0 with exceptions in SKILL.md
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The two standalone pages have no paging or published refresh schedule.
Each result carries its own dateModified as page_modified. Flag revisions
older than a year. No guarantee that the rules remain current.

Extract selected fee sections and all exemption sections in document order.
The fixture excerpts omit navigation, links and images. The concession map
itself remains on the exemptions page. The answer uses scripts/provenance.py.
Invalid topics exit 2, missing timezone 3, blocked requests 4, network
errors 5 and an unverifiable page 6. If either requested page fails, the
combined lookup fails to avoid quoting incomplete rules.
