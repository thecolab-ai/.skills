# Source notes

- Primary owner: Participating New Zealand public libraries
- Primary source: https://www.aucklandlibraries.govt.nz/
- Declared outbound hosts: ap.iiivega.com,catalogue.wcl.govt.nz,christchurch.bibliocommons.com,christchurchcitylibraries.com,discover.aucklandlibraries.govt.nz,ent.kotui.org.nz,gateway.bibliocommons.com,hamiltonlibraries.co.nz,library.tauranga.govt.nz,www.aucklandlibraries.govt.nz,www.dunedinlibraries.govt.nz,www.wcl.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.

Access on 2026-12-22: `ent.kotui.org.nz` (Hamilton, Dunedin, Tauranga) returned HTTP 403 "Checking your connection" from New Zealand and overseas. `christchurch.bibliocommons.com` web pages returned a bot check from both, but the public JSON host those pages load from, `gateway.bibliocommons.com`, answered ordinary requests without a key. `catalogue.wcl.govt.nz` and the Auckland branch page answered from New Zealand only. No library states reuse terms for its catalogue data; keep use to individual lookups.
