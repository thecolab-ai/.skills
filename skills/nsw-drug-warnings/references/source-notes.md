# Source notes

- Primary owner: NSW Ministry of Health
- Primary source: https://www.health.nsw.gov.au/aod/public-drug-alerts/Pages/default.aspx
- Data licence: CC BY 4.0 with exceptions. See NSW Health copyright and permission notice.
- Declared outbound hosts: www.health.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the current index and at most one linked year page. Read the title list
only. Check the year heading, every issue and update date, links, duplicate
URLs and the footer date. Normalise zero-width spaces, duplicate path
slashes and NSW Health HTTP links to HTTPS. Individual pages are not fetched.

The latest_data field is the most recent readable issue or update across
that year, before filtering. listed includes skipped entries. A search
without a match on a partial list exits 6. page_as_at preserves the footer independently.
In the 2025 archive the footer is earlier than the last issued warning.
A prior index year on the default query triggers a historical warning. Explicit year requests never fall back.

Exit 2 means invalid input or no matching title, 4 blocked, 5 unavailable,
6 unverifiable list. The fixture trims the 2026 list to two entries.
© State of New South Wales NSW Ministry of Health. For current information
go to https://www.health.nsw.gov.au/. See SKILL.md for terms.
