# Source notes

- Primary owner: Transport Accident Investigation Commission
- Primary source: https://taic.org.nz/watchlist
- Declared outbound hosts: taic.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses

- `https://taic.org.nz/watchlist` has one card for each topic, a summary, and the sentence
  that dates the edition. Its last card links to other countries' watchlists.
- Each topic page, such as `/watchlist/recreational-boating-safety`, repeats the summary and
  links to one PDF article. File names change, so they are always found from the page.
- Robots allows `/watchlist` and `/sites/default/files/`.

## Reading the articles

`scripts/pdf_text.py` is a copy of the standard-library reader in `acvm-register-nz`.
`scripts/pdf_lines.py` adds each word's position, and `scripts/article.py` uses it to keep the
problem and solution columns apart. Section headings are found by type size. Small raised
reference numbers in the text are dropped.

The article must name the same topic as the page that links to it. Every inquiry number in the
references must be read, or the article is reported as unreadable.

## Checked 2026-12-30

All five articles of the 2026 edition were read: 45 citations of 44 inquiries, from 1996 to 2025.

## Oddities in the source, passed on as printed

- Technologies to track and to locate: `MO-2022-206` is followed by a link labelled
  `MO-2022-201`.
- Signals: "001/26, 002/26, and 003/26 under consideration/implemented/accepted". TAIC's June
  2026 progress report gives 001/26 as accepted and 003/26 without a status, so the order does
  not fit.
- Rail corridor workers: `RO-2023-105` is given recommendations 031/24 and 032/24. The progress
  report lists 031/25 and 033/25 for that inquiry.
