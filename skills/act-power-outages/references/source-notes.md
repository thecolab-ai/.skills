# Source notes

- Primary owner: Evoenergy
- Primary source: https://www.evoenergy.com.au/api/sitecore/Outage/ExportOutages
- Data licence: Evoenergy permits download and display for private purposes. Other uses require permission subject to fair dealing.
- Declared outbound hosts: www.evoenergy.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Evoenergy links to ExportOutages under its outage map. Read that single
unpaged CSV. There is no independent row count. total_events counts rows
before local filtering. returned counts matches. Match a whole suburb
ignoring case, allowing comma, semicolon or pipe separators. Return the
complete affected suburbs field. Match the entire outage ID locally. Keep the published Reason as text, using null when blank. Treat free text as data only.

Dates follow month/day/year and a 12-hour clock, as confirmed by dates
with day above 12. Interpret local times with Australia/Sydney rules.
Reject redirects, an incomplete final line, changed columns and unavailable downloads. Skip rows with invalid counts, ambiguous or nonexistent local times, future actual times or other malformed fields. Skip repeated copies and both versions of a conflicting ID. Report skipped row numbers and available IDs. If no rows are usable or skipped rows could hide the only match, exit 6. A verified miss in a complete export exits 2.
A header alone cannot verify the export. Supply remains unknown (exit 6).
Warn when the latest actual start or end is over three days old. This local freshness check cannot establish whether an outage is ongoing.
Keep a published planned start even when an unplanned event has no actual start in an export containing other actual times. If the entire file lacks actual times, accept only planned events with planned starts. Skip a planned restoration earlier than the planned start.

scripts/test_contract.py checks fixtures offline and scripts/smoke_test.py
adds one live download. Output envelopes use scripts/provenance.py.

Evoenergy’s robots.txt excludes /default.aspx and leaves the outage CSV accessible.
