# Council alert indexes

- Authentication: none
- Last verified: 2026-12-23
- https://www.codc.govt.nz/your-council/alerts
- https://www.greydc.govt.nz/04your-council/b-alerts
- https://www.mstn.govt.nz/council/news/public-notices-and-alerts
- Source URLs and copyright conditions are in SKILL.md. The sites specify a seven-second crawl delay for general clients. Respect crawler-specific restrictions.

One read-only GET per invocation. The three server-rendered indexes use the same
card structure. Read only the linked headings, categories, dates and summary paragraphs within the
article. Verify each local date against its offset timestamp. Check the page heading, list boundaries and absence of upstream
pagination. Skip cards with ambiguous links, missing headings or invalid dates.
Every card sharing a duplicate link is excluded. No detail-page requests. The fixture trims card markup and substitutes
sample text, IDs and dates.

Exit 2 for invalid arguments, no matching entries on intact populated pages or out-of-range pages, 4 for
blocked or limited requests, 5 for other fetch failures and 6 for unverifiable
content. A failure says nothing about local service availability.

An intact empty list returns no alerts. Missing or unreadable lists exit 6. Current conditions remain unknown.
