# Source notes

- Primary owner: NSW Department of Education
- Primary source: https://education.nsw.gov.au/teaching-and-learning/curriculum/early-learning/public-preschools/list-of-public-preschools
- Data licence: © State of New South Wales (Department of Education), 2023. CC BY 4.0 with exclusions
- Declared outbound hosts: education.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One HTML document contains all four headings, including the four
alphabetical lists in the other public preschools section. No published
independent total. Check the visible last update against dcterms.modified.
Reject future dates and warn on pages over 400 days old in Australia/Sydney.

Read each listing within its heading. Strip numeric nocache parameters
from links. Preserve the external preschool link in the designated
section and distinguish the general program link from school links.
Only the department directory is fetched.

The fixture keeps examples under every heading and date metadata.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a
live check. Exit 2 means invalid input or a verified filter miss, 3 missing time zone
data, 4 blocked or limited, 5 network failure and 6 unverifiable data.

An empty directory section exits 6. A filter miss exits 2, or 6 if skipped entries could match.
