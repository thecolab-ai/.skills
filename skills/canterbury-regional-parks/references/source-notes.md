# Source notes

- Primary owner: Environment Canterbury
- Primary source: https://www.ecan.govt.nz/your-region/living-here/regional-parks/notices
- Data licence: Council copyright. Personal informational non-commercial use only.
- Declared outbound hosts: www.ecan.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no caching or paging. Parse each list item, preserving
paragraphs, list entries and stage headings. Return council asset links.
Do not download or interpret images. Embedded image data is omitted.
The fixture retains trimmed markup with sample text and dates. See the
[copyright notice](https://www.ecan.govt.nz/info/copyright) for reuse limits.

meta.total counts listed notices and returned counts matches. No single data
date or refresh schedule is reliable. page_footer_date is the separate Last
updated field and page_footer_over_year_old flags ages over 365 days. Each
date_label is the printed heading or null. label_timing only compares that
heading to today in Canterbury, using whole months for month ranges.
There is no validity calculation.

Exit 2 invalid or unmatched search, 3 missing time zone, 4 blocked or rate
limited, 5 network failure, 6 changed or empty listing. Errors produce empty
results and an error object in JSON. Access remains unknown on failure.
