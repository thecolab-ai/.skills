# Source notes

- Primary owner: New Zealand Defence Force
- Primary source: https://www.defencecareers.mil.nz/army/careers/upcoming-intakes
- Data licence: No reuse licence identified
- Declared outbound hosts: www.defencecareers.mil.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the [Army](https://www.defencecareers.mil.nz/army/careers/upcoming-intakes),
[Navy](https://www.defencecareers.mil.nz/navy/careers/upcoming-intakes) or
[Air Force](https://www.defencecareers.mil.nz/air-force/careers/upcoming-intakes)
page. The two tables are rendered in the main element. Verify the service,
headers, closed applications wording and date ordering. Course dates are
calendar days. Selection and application windows use YYYY-MM. Page metadata
describes the template, so the schedule update time and cadence are unknown.
Skip expired windows and finished courses using the New Zealand calendar.
The optional filter runs locally after reading both sections.

The fixture trims the Navy tables and omits graphics and unrelated markup.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
Navy check. Exit 2 covers invalid arguments or no listed match. Exit 4
means blocked or rate limited, 5 a network error and 6 unverifiable data,
including a search with no verifiable match in partial results.

Defence Careers robots.txt disallows this path for ClaudeBot and Meta AI agents.
