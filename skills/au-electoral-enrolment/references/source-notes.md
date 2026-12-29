# Source notes

- Primary owner: Australian Electoral Commission
- Primary source: https://www.aec.gov.au/Enrolling_to_vote/Enrolment_stats/gazetted/index.htm
- Data licence: © Commonwealth of Australia 2017, CC BY 4.0 with exceptions.
- Declared outbound hosts: www.aec.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the latest visible year/month link from the monthly AEC index,
ignoring commented-out future links. For a requested month, follow its
exact link on the index or in the linked year archive. The 2023 and 2024
archive headings include a year that must match the request. Never fall back
to the latest release. Reject redirects at every step. An index 404
can mean cloud access is blocked (exit 4). Validate the date against the
gazetted enrolment heading, page update, buildTable CSV path and
individual CSV rows. Calendar dates use Canberra time. `latest_data` is the
selected gazette's as-at date. Reject future dates. Warn if the latest
release is over 90 days old when no month was selected.

The single build CSV contains a national total, division rows and
state and territory total and average rows. Retain the published values.
Check division sums against the published totals. Flag missing summaries,
coverage mismatches and invalid or duplicate rows. No match exits 2
or 6 if coverage is incomplete. Network errors exit 4 or 5. Changed schema and unreadable files exit 6.

The fixture trims the November 2026 AEC page and CSV to two territory
rows and their summaries. © Commonwealth of Australia 2017, CC BY 4.0
with exceptions.
