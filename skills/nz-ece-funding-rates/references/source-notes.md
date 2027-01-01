# Source notes

- Primary owner: Ministry of Education
- Primary source: https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-1
- Data licence: Crown copyright, CC BY-NC 4.0 with exclusions
- Declared outbound hosts: www.education.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Fetch one HTML page per query. Check the heading, units and GST notes, count date links and tables and require ordered GST headings. Isolate missing or duplicate certification bands and rows with merged columns or no readable amounts. Count unrecognised rows separately in `unexpected_count`. Shared row spans make the table unverifiable. Reject a selected slice without any readable amount. Flag page updates older than a year as potentially stale. The publisher gives effective dates and no fixed update interval.

The fixture uses the trimmed base table layout with synthetic amounts. The [Ministry’s copyright notice](https://www.education.govt.nz/copyright) specifies non-commercial attribution terms with exclusions. No reuse right for commercial distribution is assumed.
