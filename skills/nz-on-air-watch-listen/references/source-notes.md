# Source notes

- Primary owner: NZ On Air
- Primary source: https://www.nzonair.govt.nz/watch-and-listen/
- Terms: https://www.nzonair.govt.nz/copyright-and-terms-use/ allows free reproduction that is accurate, not misleading, and acknowledges source and copyright. Producer photos and video are excluded, so the skill returns no images.
- Robots: https://www.nzonair.govt.nz/robots.txt allows everything except `/admin/` and `/django-admin/`
- Declared outbound hosts: www.nzonair.govt.nz
- Authentication: none
- Last verified: 2026-12-30, when 10 categories held 356 cards on 27 pages and every card was read

## How the pages work

- The front page shows "Latest" and up to four highlights per category. The same title appears under several headings, so `latest` joins them.
- Category addresses come from the "View all" links. The Factual category has the address `category/information/`.
- Pages are `?p=1` onwards, 16 cards each. A page past the end is answered with the last page and HTTP 200, so the skill compares "Page X of Y" with the page asked for.
- Card dates come from the displayed text. The `datetime` attribute is blank on category pages and the same wrong date on every front page card.
- One card links through an Outlook Safe Links wrapper. The skill returns the address inside it, since the wrapper can carry an email address.
- `service` is a name for the most common hosts. For any other host it is null and `host` still says where the link goes.
- Descriptions and pictures are left out. Category pages have no update timetable.

`scripts/provenance.py` builds the JSON envelope, `scripts/webpage.py` reads pages and maps failures to exit codes, and `scripts/testkit.py` supplies canned replies to the tests.
