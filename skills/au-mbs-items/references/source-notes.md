# Source notes

- Primary owner: Department of Health, Disability and Ageing
- Primary source: https://www9.health.gov.au/mbs/fullDisplay.cfm?q=23
- Data licence: Commonwealth of Australia. Personal non-commercial use only, subject to copyright and disclaimer notices.
- Declared outbound hosts: www9.health.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the fullDisplay item heading and the item-specific information block to verify the requested number. The previous and next links mark the end of one item. Associated notes below can contain other dollar amounts. Read only the fixed fee line and preserve published rounding. Dates are compared to the Australian calendar to reject future updates.

Checked GP, specialist, allied health and pathology items with one or two benefit rates, including pages without a cap. The no-record page for 99999 still has an item heading. Fixture keeps the trimmed markup with sample text and values to avoid bundling restricted content.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.

The empty fixture retains the item heading, search label, complete no-record
paragraph and legend boundary for q=99999, fetched 2026-12-26.

Read group, subgroup and subheading from the labelled rows above the
description. Missing labels have null values. Extract unique note IDs from
item links in page order, including named rules. Do not visit these links.
Exclude the associated notes section below the pager. The skip list names
unverifiable note links and benefit rates. Ignore a trailing slash, fragments
and utm_ tracking parameters when comparing the final URL. A changed origin,
item, path or other query parameter fails verification. Reject pagination,
unrecognised fee layouts and results with no verifiable benefit.
