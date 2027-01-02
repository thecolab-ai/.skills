# Source notes

- Owner: Intellectual Property Office of New Zealand (IPONZ), part of MBIE.
- List: https://www.iponz.govt.nz/about-iponz/the-journal/notified-industrial-or-international-exhibitions/
  on www.iponz.govt.nz. One request of about 455 KB, no paging, nothing cached.
- Authentication: none
- Last verified: 2026-12-30
- Seen that day: 712 entries, Journal 1466 (31 August 2001) to 1769 (27 November 2026), every row readable.
- robots.txt does not exclude the page. IPONZ says the table is compiled from its Journal publications.

## Parsing and traps

- One table with five headings: event name, event location, event dates, Journal number, publication date.
  Changed headings withhold the answer (exit 6).
- Publication dates come as `27 November 2026`, `31 October 25` and `27-Jun-25`. All are given as ISO dates
  beside the printed text. `latest_data` is the newest of them.
- `--event-year` looks for the year in the printed event dates, including `26-Oct-18`. Entries with no
  readable year among the other matches are named in `skipped`, because they cannot be ruled in or out.
- The same event can appear twice when it was notified twice or its dates changed. Both are kept.
- Journal 1526 has two publication dates in the list. Both are given as
  printed, with a note that one may be a misprint (26 May 2006 is out of order in the list).
- Blank or odd cells become null and are counted in a note. A row without an event name or with the wrong
  number of cells is skipped and named.
- The fixture is the page's text area cut to 13 real rows.
