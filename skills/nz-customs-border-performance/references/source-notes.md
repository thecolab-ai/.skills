# Source notes

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/about-us/corporate-publications
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Finding the report

The publications page links each year's report as `/media/<id>/<name>.pdf`, usually in a printable and an interactive
version. The link text must be "Annual Report" and a year. The interactive version is used. The PDF must
name the same year most often in its "Annual Report" lines.

Observed on 30 December 2026: the 2026 report, year ended 30 June 2026, 6.9 MB, 158 PDF pages. PDF page
numbers are two higher than the printed ones.

## Reading the PDF

`scripts/pdf_text.py` reads text with its position. `scripts/report.py` then takes:

- **Measures** from the boxes headed "Output performance measures": id, wording, standard, two results and any note.
  The 2026 report gives 30. The same code read 31 from the 2025 report, which was used as a check only.
- **Interceptions and trade** from set sentences, such as "During 2025/26 we intercepted: ...". If the wording changes, that
  figure is named in `meta.skipped`. It is never guessed.
- **Other illicit drugs** from the table with "confirmed" and "preliminary" columns.
- **Travellers** from the five-year table of arriving air travellers.

Charts are pictures and are not read, so there is no figure here for methamphetamine or cocaine totals.

Fewer than 15 measures, or a changed layout, is reported as changed data.

## Terms

CC BY 4.0 with credit to the Crown, on the Customs copyright page. `robots.txt` does not exclude the page or the reports.
