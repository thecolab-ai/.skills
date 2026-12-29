# Source notes

- Primary owner: Australian Government ABN Lookup
- Primary source: https://abr.business.gov.au/Tools/DgrListing
- Data licence: No open reuse licence identified. See ABN Lookup disclaimer.
- Declared outbound hosts: abr.business.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

ABN Lookup links DownloadDgrEndorsed and DownloadDgrFunds from the DGR
listing. Fetch one official fixed-width text download per request. Preserve
dates and statuses literally. The files are separate snapshots.

Check actual headings and divider widths. Observed one-based start columns
differ from the guide for entity ItemType (272) and fund Entity Name (286)
and Item (487). Entity records have a trailing space on a separate line.
Check every record and reconcile the footer count before filtering.
Identify unreadable records by one-based data row and ABN where legible.
Totals and offsets count readable matches. If skipped rows prevent verifying
an empty page, exit 6.

The files label a run time without a zone. There is no guaranteed refresh
interval. Warn on dates more than two days behind UTC and reject dates over one day ahead
as a local check. Invalid inputs and no match exit 2, access refusals 4,
network failures 5 and changed files 6. Treat errors as unknown.

The fixtures keep trimmed report structures with synthetic records and
adjusted counts. See the ABN Lookup disclaimer linked in SKILL.md.

ABR robots.txt permits reference searches, excludes AI training and blocks named crawlers including GPTBot, ClaudeBot and CCBot.

A report with no records exits 6. Unmatched filters and offsets past the end
exit 2 only when all records were readable.
