# Source notes

- Owner: Intellectual Property Office of New Zealand (IPONZ), part of MBIE.
- Page: https://www.iponz.govt.nz/about-iponz/the-journal/ on www.iponz.govt.nz. One request, nothing cached.
- Authentication: none
- Last verified: 2026-12-30
- Seen that day: 177 issues, 1598 (31 August 2012) to 1774 (30 April 2027), and six PDFs, 1765 to 1770.
- robots.txt excludes `/assets/_generated_pdfs/` and `*/downloadpdf`. The Journal PDFs are elsewhere, and
  this skill links to them without downloading them.

## Parsing and traps

- The table is headed `Journal No.`, `Publication date` and `Registration` under "Expected journal publication dates".
- PDF links are read from the page and matched by the issue number in the link text. Issue 1769's file
  name is misspelt (`informaton`), so addresses are never built.
- Months are read by their first three letters. Issue 1676 is printed "22 Febuary 2019". The printed text is
  kept in `publication_text` and `registration_text`.
- A registration date before publication is given as null with a reason. Seen on issue 1683 only.
- An issue listed twice with different dates is withheld and named.
- `latest_data` is the newest publication date that has already passed. The calendar's own end is `calendar_ends`.
- If no issue is ahead of today, the calendar has not been updated and `next` fails instead of saying none is coming.
- The fixture is the page's text area with the calendar cut to 11 rows.
