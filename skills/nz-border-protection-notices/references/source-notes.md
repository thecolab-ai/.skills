# Source notes

- List page: https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/intellectual-property-rights-and-border-protection-notices
- The page names its list in `data-category` and loads it from
  `/api/listing/items?category=<id>&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent`.
  The id is read from the page on every run. Pages count from 1 and 100 a page is accepted.
- Checked 30 December 2026: 294 notices, all PDFs. 245 titles end in a trade mark sign, 41 in a
  copyright sign. The kind of the other 8 comes from the sign inside the title or the words of
  the summary.
- Titles and summaries hold invisible characters, which are removed.

## Documents

80 of the 294 were read on 30 December 2026 (326 entries): every copyright and unusual title,
and a spread of trade mark notices.

- Trade mark: holder, then for each mark its number, "Date Accepted" with any re-acceptances
  in brackets, "Date Expires", type, name and classes.
- Copyright: holder, then accepted and expiry dates followed by one or more works. One notice
  (Viacom) gives each work an expiry date and no accepted date.
- Geographical indication: registrant, number, dates, name and what it relates to.
- Each ends with "Contacts:", naming a law firm and usually a person. Those lines
  are left out. Goods lines can start with words such as "mobile phones", so only labels with a
  colon count as contact details.
- The number of printed "Date Expires" lines is checked against the entries returned.
- Some print an expiry date already past (6 entries), a date as 18/07/2028, or a re-acceptance
  date in the future (trade mark 1131399). These are given as printed and noted.
- Artwork pages have no text. They are counted in a note and make the answer partial.
- A document whose holder or dates cannot be read as text is an error that gives its address.
- `scripts/pdf_text.py` is a copy of the reader in `acvm-register-nz`.
- Test documents are built from lines of real notices with invented contact lines, because the
  real files name people.
- robots.txt (30 December 2026) leaves `/business/`, `/api/` and `/media/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/intellectual-property-rights-and-border-protection-notices
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30
