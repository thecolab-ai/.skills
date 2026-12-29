# Source notes

- Primary owner: New Zealand Media Council
- Primary source: https://www.mediacouncil.org.nz/rulings/
- Data licence: Copyright New Zealand Media Council. No open licence found.
- Declared outbound hosts: www.mediacouncil.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

GET /rulings/ or ?index=100 for page 1 and so on. Verify both sets of
page links and the current page marker. Read the four named columns.
The fixture trims one corporate entry and the corresponding header.
GET /rulings/{slug}/ for the labelled fields inside rulings-hero.
The text of the ruling may contain more detailed or mixed findings.
The meeting date belongs to each case. No archive update time or
cadence observed, so latest_data is omitted.

An archive page with column headings but no rulings exits 6, as the source gives no notice to confirm it.
Exit 2 indicates bad input or no match on the page, 4 blocked, 5 unavailable
and 6 a changed or incomplete page or no structured decision header.
