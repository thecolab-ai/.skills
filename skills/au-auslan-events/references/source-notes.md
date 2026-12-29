# Source notes

- Primary owner: Auslan Stage Left
- Primary source: https://auslanstageleft.com.au/upcoming-shows/
- Data licence: Some rights reserved. No open licence identified.
- Declared outbound hosts: auslanstageleft.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public calendar page per request. Read only the cards between the
upcoming and past headings. No pagination observed. An explicit “No Shows”
is different from a missing list. State selection uses the site's links
because location strings do not always include a state. No country or
location inference. Preserve any leading sold-out or cancellation label.
A description mentioning a previous sold-out tour is not a status label.

Event detail lookups fetch only a verified listing link under /events/.
Check its canonical URL, title and dates. The site uses straight and
typographic punctuation interchangeably. Return the time text and the
visible location lines joined with commas. Omit interpreter names,
biographies and booking links. From the listing description, preserve a
leading “Auslan access to” sentence as `access_note`. This is a limited
extract and may omit detail from the linked event.
Fixtures trim public markup to calendar fields and one matching time.

The calendar has no revision timestamp. Cite each event's own dates and
the retrieval time. The [terms page](https://auslanstageleft.com.au/terms-and-conditions/)
has no detailed conditions as of verification. Copyright remains with
the respective owners.
