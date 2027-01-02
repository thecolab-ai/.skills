# Source notes

- List page: https://www.customs.govt.nz/business/tariffs/tariff-concession-notices
- The page names its list in `data-category` and loads it from
  `/api/listing/items?category=<id>&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent`.
  The id is read from the page on every run. Pages count from 1 and 100 a page is accepted.
- Checked 30 December 2026: 545 notices, all PDFs, numbered from 2018 to 2026: 275
  advertisements and 270 approvals. Every one has its number in the title or the address.
- 22 December 2022 is the publication date of notices loaded together, back to 2018.

## Documents

127 of the 545 were read on 30 December 2026: a spread over every year and all the unusually
titled ones. They held 4,698 rows. Every concession reference in their text came back as a
row. One, approval 2 of 2020, is a scanned picture and is reported as unread.

- Advertisement: closing date, then one schedule with tariff item, goods, applicant, Part 2
  reference, application reference and category.
- Approval: up to four schedules. First: approved. Second: approved subject to purposes and
  conditions. Third: withdrawn. Fourth: declined. Only those used are printed.
- Notices for unused concessions are long (often more than 100 rows) and may have no tariff item
  or applicant column.
- Words are placed in columns by where they sit on the page, from the table's own heading.
- Oddities met and handled: goods touching the applicant's name; the reference printed under the
  Part 2 heading (33 of 2021, 15 of 2021); a reference broken in two (10 of 2021); text a little
  higher than the rest of its row (35 of 2019); headings repeated on each page; a category
  repeated beside a second tariff item; tariff sections and chapters in place of items.
- Approval 7 of 2021 calls itself 2020/07 inside the document. This is noted when read.
- A table line that fits no row is named and makes the answer partial.
- An applicant with no sign of being an organisation is left null, in case it is a person.
- `scripts/pdf_text.py` is a copy of the reader in `acvm-register-nz`, with each word's place
  on the page added and a letter counted as visible when its edge alone is cut off.
- Test documents are built from the words of real notices, in place, with invented addresses.
- robots.txt (30 December 2026) leaves `/business/`, `/api/` and `/media/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/business/tariffs/tariff-concession-notices
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30
