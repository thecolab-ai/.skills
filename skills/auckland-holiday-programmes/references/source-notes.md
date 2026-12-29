# Source notes

- Primary owner: Auckland Council Pools and Leisure
- Primary source: https://www.aucklandleisure.co.nz/school-holiday-programmes-for-kids-and-teens/
- Data licence: Auckland Council copyright. No open licence stated.
- Declared outbound hosts: www.aucklandleisure.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Check every location card linked to the programmes panel before
filtering. For one centre fetch only the matched public location page.
Verify the title and use the school holiday panel. Ignore facility opening
hours, after-school programmes, forms and email addresses. No PDF fetches.

The date labels give weekdays and months. Use the schedule link title
for the possible calendar years and require a unique weekday match for
each endpoint. A January-only programme can use a two-year summer title.
Warn on expired ranges in Pacific/Auckland time. Reject missing schedules and
unexpected ranges over 90 days. Te Matariki lists a temporary closure in its programme panel.
Report that notice instead of the undated spring timetable.

The trimmed fixture combines two directory cards with the East Coast Bays
panel. Styling and unrelated text are removed. Tests use a fixed date.

Exit 2 means invalid or ambiguous input, 4 blocked or rate limited,
5 a network error and 6 incomplete or changed data.

An empty locations section or a grid of empty placeholders returns no
rows with an availability warning. Unrecognised markup exits 6. Check
`meta.skipped_count` and `meta.skipped` for incomplete cards. Address
lookup requires a complete directory. Ambiguous or unmatched searches
in a populated, complete directory exit 2. A `closure_notice` takes precedence over
seasonal details. Report it with the centre page and leave programme dates,
hours and any proposed alternative location unconfirmed.
