# Source notes

- Primary owner: NZ On Air, for the Ministry of Business, Innovation and Employment
- Primary source: https://www.nzonair.govt.nz/funding/game-development-sector-rebate-scheme-gdsr/gdsr-recipients/
- Also used: the parent scheme page, and media releases at https://www.nzonair.govt.nz/news/?type=media-releases
- Terms: https://www.nzonair.govt.nz/copyright-and-terms-use/ allows free reproduction that is accurate, not misleading, and acknowledges source and copyright.
- Robots: https://www.nzonair.govt.nz/robots.txt allows everything except `/admin/` and `/django-admin/`
- Declared outbound hosts: www.nzonair.govt.nz
- Authentication: none
- Last verified: 2026-12-30, 116 entries (43 in 2026, 40 in 2025, 33 in 2024)

## How the pages work

- Each year is a `details` element and each is marked up differently. 2026 is a bullet list, 2025 is one paragraph per studio with a blank one at the end, and 2024 has bullets under paragraphs that name a dollar band. "- N/A" under a band means nobody was in it, reported as `bands_with_nobody`.
- Band edges are the source's own and are uneven, for example `$50k-$100k` then `$101k-150k`.
- An entry too long to be a name is skipped and reported, so one odd line does not lose the list.
- `totals` reads the media release listing until June 2024, when the first round was announced, and keeps titles with "GDSR" and "recipients" or "data released". Amounts are quoted in full sentences since the totals differ in what they cover: the 2024 release gives both the round and the running total with the pilot phase.
- On the scheme page the `datetime` attributes are malformed (`2027-02-26 :00`). Dates and times come from the displayed text, and a stated weekday must agree.
- Lists are added each June or July. Dates for the next round appear around December.

`scripts/provenance.py` builds the JSON envelope, `scripts/webpage.py` reads pages and maps failures to exit codes, and `scripts/testkit.py` supplies canned replies to the tests.
