# Source notes

- Primary owner: Advertising Standards Authority
- Primary source: https://asa.co.nz/decisions/search-browse-decisions/
- Data licence: Copyright Advertising Standards Authority. No open licence identified.
- Declared outbound hosts: asa.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public Search / Browse Decisions page supports _s and /page/N/. Use
one GET per lookup. Read just the echoed search values and pagination counts
from the page, and one heading and first substantive paragraph per article.
No follow-up requests, complaint narratives or complainant or applicant fields. Reject
mismatched queries, totals, repeated links or unrecognised article markup.

The site describes a recent searchable set and links separately to NZLII
for older decisions. No index update schedule identified. Use only labelled
listing dates, never dates mentioned in summaries or inferred from links.
The fixture trims two listing types and pagination markup, replacing titles,
parties, numbers and links. See SKILL.md for access, reuse and error handling.

The site’s robots.txt permits reference use, excludes AI training and disallows named crawlers including GPTBot and ClaudeBot.
