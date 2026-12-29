# Source notes

- Primary owner: University of Canterbury
- Primary source: https://www.canterbury.ac.nz/study/study-support-info/dates-and-timetables/key-university-dates
- Data licence: University of Canterbury copyright. Prior express written permission required for copying, distribution or commercial use.
- Declared outbound hosts: www.canterbury.ac.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public page, no paging. Each year heading groups ordered timeline entries up to an annual calendar link. The parser checks the calendar directory year and reads the displayed range and paragraphs. Linked calendar files and PDFs are outside scope. Some 2027 exam calendar filenames appear to end one day later than the visible dates. Only the displayed dates are reported. Do not infer extra exam days from filenames.

The page dateModified supplies latest_data. Update frequency is unknown. A warning flags a page over 365 days old or a timeline with no remaining dates. The offline fixture models the observed structure and date formats using substitute text.

Duplicate entries and malformed dates or events are skipped and identified by year and position. Exit 2 covers invalid filters and no match, 4 blocked requests or rate limits, 5 network failures and 6 unverifiable structure or no verified match with skipped entries.

A year heading and calendar link alone cannot confirm an empty year. Missing years trigger a partial warning alongside verified matches. A wholly missing timeline or inconclusive search exits 6.
