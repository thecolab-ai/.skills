# Source notes

The Commission's page links each determination and its attachments as PDFs. The skill takes the newest "Attachment B" (the terms, 75 pages) and the
determination of the same date, and checks that the terms name the same decision number. PDFs are kept for 24 hours under
`~/.cache/thecolab-skills/`; the page is read every time.

- The current decision is **[2026] NZCC 55** of 10 December 2026, in force from 20 December 2026. Its file name and link text say
  "NZCC25". The skill reads the number from the document.
- It expires on 19 December 2031, or earlier if the service loses its designated status.
- `scripts/pdftext.py` reads text and ruled lines from the PDF, `scripts/grid.py` puts them back into tables. No OCR.

| Command | Where in the terms |
|---|---|
| `times` | process timing tables, pages 46, 50, 51, 55, 58, 60 and 62: 13 rows |
| `steps` | Appendix Table 2, pages 71 to 73: 12 rows |
| `rules` | 82 definitions (pages 10 to 14) and 384 numbered paragraphs |

- Column order differs between tables. Each table's headings are checked before it is read.
- In the timing tables one column covers complex landline and complex mobile ports; it is given under both. Where a table has one
  column for everything, all four types get it.
- Appendix Table 2 has the new provider's part of a simple mobile switch as "Within one Working Hour" (page 71). The timing table on page 50
  has 30 working minutes, and 10 for the old network. The skill compares the two tables each time and warns where they differ.
- Service levels are expected to be met 95% of the time by companies with more than 40 ports a month (paragraph 381).
- Flowcharts are drawings and are not returned.

## Access

- Primary source: <https://www.comcom.govt.nz/regulated-industries/telecommunications/regulated-services/copper-services/local-and-mobile-number-portability/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
