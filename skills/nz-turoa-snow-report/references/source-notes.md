# Published resort snapshot

Primary source: https://www.pureturoa.nz/snow-report
Authentication: none
Last verified: 2026-12-23

One uncached GET. Read the day/month/year and 12-hour Updated on field
in presumed Pacific/Auckland time. Reject ambiguous, impossible and
future updates and hidden timestamp containers. A change of local calendar date or age over six hours
flags the report as stale. That threshold is a skill precaution.
Use only dated historical wording. Current conditions are unknown.

The four unpaged facility lists use the same lift-grid layout. Bound each list to its own column and check heading and container visibility.
Match each text label to the visible icon. Return section, name, label and nullable note
in results. Meta has UTC retrieval, local update, facility totals, partial and
skipped details, separate ski area and snow figures in cm. Do not use any
weather or road panel. The fixture keeps trimmed markup with sample values.

Exit 2 for invalid inputs, 4 for blocks or throttling, 5 for other fetch
failures, 6 for changed identity, paging, unreliable timestamp or unreadable facility lists with no usable rows.

A blank facility list has an unknown total. Other verified sections can still be returned as partial results. A report without any verified facilities exits 6.
