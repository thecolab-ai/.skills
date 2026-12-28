# Source notes

- Primary owner: Special Broadcasting Service Corporation
- Primary source: https://www.sbs.com.au/audio/podcasts
- Data licence: SBS terms and conditions. Personal non-commercial search and citation only.
- Declared outbound hosts: www.sbs.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Only read the public /audio/podcasts page on demand. No account,
cookies, caching or separate search endpoint. Match displayed series
anchor text and href against the label and destination in the anchor's
data-clickevent metadata. Read placement from the same element.
Require the preceding h2 and the series link to be visible, including
their enclosing elements. Keep both podcast shelf types. Exclude promos, episode links,
playlist thumbnails and More controls. No paging on this page. Other
collections and linked pages are outside scope. Currency unknown.

Read series-audio-language and series-itunes-category labels only inside
the same visible playlist card as the series link. Do not copy these
labels to other appearances of a series.

The fixture uses the trimmed link attribute structure with invented
titles, headings and destinations. No SBS programme material is bundled.
scripts/test_contract.py runs offline. scripts/smoke_test.py also checks
a live query. scripts/provenance.py supplies the common output envelopes.

Robots.txt permits user-triggered search and citation and excludes training crawlers including GPTBot.
