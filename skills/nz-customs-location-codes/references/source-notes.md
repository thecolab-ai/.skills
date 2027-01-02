# Source notes

- Landing page: https://www.customs.govt.nz/business/trade-single-window-tsw/location-of-goods-codes
- The workbook address (`/media/<id>/location-of-goods.xlsx`) changes with each edition, so
  it is read from the landing page on every run. Exactly one `.xlsx` link is expected.
- One sheet, `Page1_1`. Row 1 is "LOCATION OF GOODS CODE LIST as at December 17, 2026",
  rows 2 to 4 are instructions, row 5 is the header and data starts in row 6.
- Header: Premises Name, Physical Address, City, TF Code/Port Authority Code, CCA Code/Port
  Code, Notification Type. The header row is found by its text, not its number.
- Checked 30 December 2026: 327 records, all six cells filled, every code stored as text.
  Notification: 266 Email, 29 Messaging, 32 Not set up to receive TSW delivery notifications.
- A record with no name, or with neither code, is left out, counted and named by its row in
  `meta.notes`, and `meta.partial` is true. Other blank cells are returned as null.
- The landing page prints its own as-at date. If it differs from the workbook's, a note says so.
- Customs' separate supplier code datasets have a no-derivatives licence. This is not one of them.
- robots.txt (30 December 2026) leaves `/business/` and `/media/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/business/trade-single-window-tsw/location-of-goods-codes
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30
