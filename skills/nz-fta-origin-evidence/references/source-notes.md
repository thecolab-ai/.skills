# Source notes

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/information-releases-and-legislation/legislation/international-agreements/free-trade-agreements
- Declared outbound hosts: www.customs.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

- The directory page lists 19 agreements as tiles. The sidebar also links a page that returns 404, so tiles are used.
- Each agreement page prints "Page updated: 03.00pm 19 October 2026" in New Zealand time. This is `latest_data`.
  The sitemap's later `lastmod` is technical and is not used.
- Text is read from `<main>`, split at `h1` to `h5` and at accordion `summary` elements. A page without a closing
  `</main>` or `</html>` is refused.

## Rule annexes

- Found on each request by their link text on the agreement's page, so a replaced file is followed and a renamed one is an error.
- EU: Annex 3-B, certified 27 March 2024, 327 rows. Rows with several goods have one part for each.
  Appendix 3-B-1 (origin quotas and alternatives) is not read. Footnotes point to it.
- CPTPP: Annex 3-D (2022), certified 9 November 2021, 1,183 rows. Annex 4-A (2022) for textiles, 93 rows, is used for
  chapters 42, 50 to 63, 66, 70, 94 and 96.
- `scripts/pdf_text.py` reads text positions and drawn lines, and `scripts/rules_table.py` uses the drawn cell borders to
  join each code to its rule. Rows that run over a page are joined. On 30 December 2026 every row in the three files was read,
  the codes were in ascending order without overlap, and the code column matched an independent `pdftotext` extraction.
- Other agreements' annexes have other layouts and are linked by `evidence`, not parsed.

## Terms

Customs copyright page: CC BY 4.0 with attribution, third-party exceptions. `robots.txt` does not exclude these pages or
`/media/` files. MFAT-hosted documents are outside this skill because MFAT's terms restrict automated access.
