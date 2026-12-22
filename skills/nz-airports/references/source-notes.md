# Source notes

- Primary owner: Participating New Zealand airport operators
- Primary source: https://h2g.aucklandairport.co.nz/api/
- Declared outbound hosts: api.adsb.lol,h2g.aucklandairport.co.nz,www.christchurchairport.nz,www.queenstownairport.co.nz,www.wellingtonairport.co.nz
- Access mode: html-readonly
- Authentication: mixed. Only the Auckland (AKL) scheduled board needs credentials; Christchurch, Wellington, Queenstown and AKL ADS-B are keyless
- Last verified: 2026-12-22 (all keyless sources live; the AKL scheduled board was not tested, as no credentials were available)

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.
