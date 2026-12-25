# Source notes

- Primary owner: Makita Australia
- Primary source: https://makita.com.au/promotions
- Data licence: © Makita Australia. All rights reserved.
- Declared outbound hosts: makita.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET. Each card pairs one banner with its own model list,
promotion dates, final claim date and campaign link. The folder and
campaign identifier must agree. No verified update schedule. The fixture
keeps only factual fields and reduced markup for two cards.

latest_data is the JSON-LD Article dateModified for the promotions URL.
It predates the offers seen at verification. Individual cards have no
verified refresh date. Missing or ambiguous revisions return null.

Robots.txt excludes named crawlers including GPTBot and ClaudeBot from the promotions page.
