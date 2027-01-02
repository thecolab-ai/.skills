# Source notes

- Owner: Intellectual Property Office of New Zealand (IPONZ), part of MBIE.
- Page: https://www.iponz.govt.nz/support/timeframes/ on www.iponz.govt.nz. One request, nothing cached.
- Authentication: none
- Last verified: 2026-12-30
- Seen that day: 39 entries. Trade mark queue for December (filed up to 7 October 2026), trade mark
  targets as of September 2026, patent and design estimates as of 22 October 2026.
- robots.txt does not exclude the page.

## Parsing and traps

- Entries are read by heading (right, then stage), from sentences, list items, the patent table and the
  bold labels under Proceedings.
- The trade mark section mentions the usual 15 working days beside the current 60. Sentences that begin
  "These timeframes" or "These estimates" supply the date only, never a target.
- Patent estimates are said to be updated every three months, the trade mark box monthly.
- `latest_data` is the newest date IPONZ states among the entries returned. It is absent when none is dated.
- Text with no figure (receipts "within minutes", how to ask for expedited examination, committee meeting
  dates) is not returned.
- A sentence with more than one length of time is skipped and named instead of guessed.
- The trade mark, patent and design headings must each appear once. Otherwise the answer is withheld (exit 6).
- The fixture is the page's own text area as served on the verification date.
