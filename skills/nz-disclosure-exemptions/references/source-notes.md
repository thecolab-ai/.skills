# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/regulated-industries/electricity-lines/information-disclosure-requirements-for-electricity-distributors/exemptions-to-information-disclosure-requirements/
- Airports: https://www.comcom.govt.nz/regulated-industries/airports/information-disclosure-requirements-for-airports/exemptions-to-airports-information-disclosure-requirements/
- Fibre: https://www.comcom.govt.nz/regulated-industries/fibre/information-disclosure-requirements-for-fibre/exemptions-to-information-disclosure-requirements/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Pages

Links sit in `<main>` as `a.download-block__file` with the title in `span.file__title`:
43 electricity, 19 airport and 16 fibre documents, no paging. Every title ends in a date.
The page order is not by date, so the skill sorts. robots.txt excludes only /admin, /dev
and error pages.

## Letters

`scripts/pdf_text.py` reads PDFs with the standard library. It is a copy of the reader in
`acvm-register-nz` with one field added (`y`, the height of each row). `scripts/letters.py`
rebuilds the numbered paragraphs, headings and footnotes.

Checked on 37 of the 78 documents: 30 have text, and their words matched a separate PDF
text tool. Seven older ones are scans: some have a hidden machine-read layer, which is not
used because it holds errors.

- The November 2023 Enable Networks amendment is marked up. Struck-out lines are left out
  and reported.
- The Wellington Airport letter of May 2026 has a date blacked out in paragraph A9, so
  that sentence ends in "is .".
- Two letters can share one PDF. The second is under a section starting "Attached letter".
- Tables inside letters come out row by row with cells separated by ` | `.
