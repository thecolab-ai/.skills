# Source notes

- Primary owner: Vodafone Australia and Launtel
- Primary source: https://www.vodafone.com.au/network/status/outage-register
- Data licence: © 2020 TPG Telecom Ltd. © Launtel. See provider terms below.
- Declared outbound hosts: www.vodafone.com.au,outageregister.launtel.net.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27
One public GET for the selected provider's
[Vodafone CSV](https://www.vodafone.com.au/content/dam/vha/documents/others/network-outage-register.csv)
or [Launtel CSV](https://outageregister.launtel.net.au/data/outage-register.csv).
No paging or cache. At verification the respective registers had eight
and three nonblank entries. Warn if either shrinks, since records can expire. An intact header alone returns zero listings with a warning that records may be missing. Require a final newline,
unique references and twenty fields per readable record. Ignore blank padded
rows. Report malformed records by reference or line number. Broken quoting,
unexpected page markers and repeated headers invalidate the file. A search
with skipped rows and no readable match exits 6. State names map to the
codes in the affected states column.
There is no independent count or checksum for the CSV.

Use UTC+11 as an upper date bound for mainland Australian dates. Do
not assign that offset to events. Flag duration discrepancies above
30 seconds and publication dates before the end. Vodafone had a colon
in a postcode list and an October publication date for a November event.
Preserve all original values in JSON. No automatic corrections.

[Website terms](https://www.vodafone.com.au/about/legal/online) restrict
Vodafone reuse. [Launtel](https://outageregister.launtel.net.au/) lists
no open licence. Fixtures preserve the formats with synthetic incidents.

Exit 2 invalid or unmatched query, 4 blocked, 5 unavailable, 6 changed
or incomplete register.

Vodafone’s robots.txt excludes /documents/ but leaves this /content/dam/ CSV path open to general crawlers.
