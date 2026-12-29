# Source notes

- Primary owner: 95bFM
- Primary source: https://95bfm.com/top10
- Data licence: No open licence identified.
- Declared outbound hosts: 95bfm.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The current and archived five-column tables have different labels and
date headings. Use the weekday, day, month and year URL format seen on
the archive and require the complete date to match. Do not follow forms.
Expect ten consecutive positions on a single page, with unique songs.
Exclude comments and scripts before counting chart rows.

Invalid filters or no match on a complete chart return 2. Refusals return 4.
Retrieval failures including missing archive pages return 5. Changed headings,
missing rows and redirects return 6. Within ten rows, skip unreadable positions
and later duplicates without renumbering. If there are skips and no readable
matches, return 6. The fixture retains one row and a trimmed heading.

Allow at least 10 seconds between 95bFM requests per robots.txt, which excludes /search/ and named crawlers including GPTBot and permits reference use but no AI training.
