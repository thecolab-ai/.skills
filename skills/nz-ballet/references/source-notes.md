# Source notes

- Primary owner: Royal New Zealand Ballet
- Primary source: https://rnzb.org.nz/
- Data licence: No open data licence found
- Declared outbound hosts: rnzb.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the homepage or /show/{slug}. Read the server-rendered
Next.js template data. No pagination or refresh cadence observed.
Cross-check homepage links, venue names and the full set of visible
session clocks. Each clock must appear under the matching city and venue
heading. Skip all conflicting copies of a venue and start time, even when
only one clock appears on the page. Count skipped records against any published total. Extra
unexplained links or clocks invalidate the page. Session extras and activity
text come from extras, optionalField and optionalFieldTooltip.

The embedded dates have a +00:00 suffix but their clock digits match the printed NZ dates and times, so assign the NZ
zone to those digits. Stop if that convention changes. past_date
compares the end date of a run or individual date with the NZ day.
No page update timestamp observed, so latest_data is omitted.

Fixture keeps the relevant fields from a single production and one
performance. Exit 2 means invalid input or no match, 4 blocked, 5
unavailable (including removed pages) and 6 unverifiable page.

An empty listing requires an explicit zero total and a consistent page. Otherwise exit 6. Performance dates remain unknown.
