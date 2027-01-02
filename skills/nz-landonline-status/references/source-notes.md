# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://www.linz.govt.nz/products-services/landonline
- Data licence: CC BY 4.0 unless otherwise specified, https://www.linz.govt.nz/copyright
- Declared outbound hosts: www.linz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Where notices appear

1. "Message centre" above the main text: `article.landonline-message` with an `h3` and `.landonline-message__body`. All messages are returned.
2. The paragraphs above the fold-out sections. Only those that mention an outage, closure, maintenance or fault are returned.
3. The fold-out section "When is Landonline available?". It has "Normal hours" and, at times, special hours such as "2026-27 holiday hours".

The page says: "Planned outages, sometimes required for system maintenance purposes, will be notified on this page and by direct email to registered users."

## Proof of an empty answer

"No notices" is only reported when the whole page arrived, its title is Landonline, and the "When is Landonline available?" section could be read. Otherwise the skill exits 6, as it does when the Message centre holds wording in a layout it does not know and nothing else was found. What the Message centre looks like with no messages has not been seen.

## Dates

A start and an end are taken only from wording with a time and date for each, or two times on one date. A weekday that does not match its date leaves both null. A start without a year takes the year of the end, or the year before when that is what fits. Other wording gives null.

robots.txt excludes `/search/` and administration paths, not this page.

## Errors

2 unknown option. 4 blocked, including an empty HTTP 202 reply. 5 unavailable. 6 changed layout.

`tests/fixtures/landonline.html` is trimmed from the page of 30 December 2026.
