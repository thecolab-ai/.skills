# Source notes

- Primary owner: New Zealand Winegrowers
- Primary source: https://www.nzwine.com/en/media/statistics-reports/vineyard-snapshots/
- Data licence: No open licence identified
- Declared outbound hosts: www.nzwine.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Check the heading, register note and newest labelled national PDF link. Warn on past prediction years and reject years beyond next year in New Zealand. Fetch one PDF and read bounded compressed streams in page order. The single-page snapshot needs a matching heading and all 11 region labels in order. Isolate invalid measurements before filtering. Withhold both regional sums if any pair is unusable. Input errors exit 2, unavailable time zone data 3, blocked requests 4, network failures 5 and changed data 6.

The 2027 prediction uses the 2026 Biosecurity Vineyard Register. The map omits the ha suffix for Marlborough planted area. The publisher describes the snapshot in hectares and the reader accepts this omission only in that field. The regional planted figures total 42,356 ha while the national figure is 42,357 ha. The [listing](https://www.nzwine.com/en/media/statistics-reports/vineyard-snapshots/) gives 41,314 ha producing against 41,313 ha across regions. No cause is specified.

The PDF gives the count and average directly. Its two colour columns encode each planted total after the variety percentages. Use the printed label order to isolate missing percentages. Keep the two “other” shares separate. A changed set or order of chart labels requires review. The date alongside the current PDF link also appears on some older links, so it only identifies the listing. The fixture retains table facts and selected text markers in reading order. Tests compress those into a small artificial PDF stream.

NZ Wine robots.txt does not disallow the national snapshot path.
