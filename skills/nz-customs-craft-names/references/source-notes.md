# Source notes

- Page: https://www.customs.govt.nz/business/import/lodge-your-import-entry/craft-names-and-flight-numbers
- The page links one text file, `/media/<id>/craftnames.txt`. The address is read from the
  page on every run because the id can change.
- Plain ASCII, one name a line, CRLF line ends, no header, no date, not in strict order.
- Checked 30 December 2026: 16,330 lines, 16,323 distinct. Seven names are listed twice.
  Five names hold two spaces in a row, and one line reads `RESPONDER\x0d`. All are kept as they are.
- The file's date is the `Last-Modified` header, read with one HEAD request. Customs says the
  list is updated daily, so a date more than seven days old gets a note.
- A file with fewer than 1,000 names, control bytes or markup is refused as changed. An accented
  name would be read as UTF-8 or, failing that, Windows-1252; none was listed on that day.
- `/api/datafiles/craft`, used by the page's own search box, gave the same file.
- robots.txt (30 December 2026) leaves `/business/` and `/media/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/business/import/lodge-your-import-entry/craft-names-and-flight-numbers
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30
