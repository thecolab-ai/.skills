# Source notes

- Primary owner: Australian Transport Safety Bureau
- Primary source: https://www.atsb.gov.au/investigations
- Data licence: CC BY 4.0 with exclusions in SKILL.md
- Declared outbound hosts: www.atsb.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The register uses zero-based page links and one-based page labels.
Check both, the next and last controls, and twelve cards on non-final
pages. The final page has no independent row count. The site can ignore
keyword query strings, so filtering is local. Check each date against
the visible card text. A card date may differ from dates in the title.
Skip individual invalid cards with their position and identifier when available.
Preserve the actual detail URL because historical identifiers can differ
from URL slugs. No update cadence is specified.

Fixture adapted from two Australian Transport Safety Bureau investigation
cards, MO-2026-003 and MO-2026-002, under CC BY 4.0. Markup is trimmed
and paired with a sample final-page control for offline testing.

ATSB robots.txt excludes /search/ and administrative pages and leaves the investigations listing accessible.
