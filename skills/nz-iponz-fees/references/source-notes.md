# Source notes

- Owner: Intellectual Property Office of New Zealand (IPONZ), part of MBIE.
- Pages: https://www.iponz.govt.nz/get-ip/trade-marks/fees/, and `/get-ip/patents/fees/` and `/get-ip/designs/fees/` beside it.
  One request per page asked for, one at a time. Nothing is cached.
- Authentication: none
- Last verified: 2026-12-30
- Seen that day: 10 trade mark, 29 patent and 6 design entries. Domestic trade mark and patent fees
  updated 13 February 2020, PCT international fees 1 December 2026, no date on the designs page.
- robots.txt excludes `*/downloadpdf` and generated PDFs, not these pages.

## Parsing and traps

- Every table headed `Item` and `Amount (excluding GST)` is read with the heading above it. Any other
  heading is skipped and named, so a GST-inclusive table can never be mixed in.
- An amount that is not a dollar figure is skipped and named, never read as zero or free.
- The page must still say the fees are in New Zealand dollars without GST. Otherwise nothing is returned (exit 6).
- `latest_data` is the newest `fees_updated` among the fees returned. It is absent when none has a date.
- With all three pages asked for, one unavailable page makes the answer partial. If all fail, it is an error.
- IPONZ points to WIPO's own PCT fee schedules as the most current for international fees.
- Fixtures are the pages' own text areas as served on the verification date.
