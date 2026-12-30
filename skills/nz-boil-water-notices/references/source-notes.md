# Source notes

- Primary owner: Kaikōura Hurunui Water Services and district councils
- Primary source: https://khws.co.nz/boil-water-notices/
- Data licence: Mixed. Check each supplier’s terms. No general reuse grant.
- Declared outbound hosts: khws.co.nz,www.mackenzie.govt.nz,www.ashburtondc.govt.nz,www.tararuadc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one HTML page without following links. The Kaikōura Hurunui table labels old and new entries together. Preserve printed times including forms without a colon. Skip undated or empty rows and future dates. Isolated damaged table rows or Mackenzie blocks are reported alongside verified entries. If all entries fail, exit 6. No update interval is assumed.

The public [Mackenzie](https://www.mackenzie.govt.nz/services/water/water-alerts), [Ashburton](https://www.ashburtondc.govt.nz/services/water-services/projects-and-information/maintenance-shutdowns%2C-restrictions-and-notices) and [Tararua](https://www.tararuadc.govt.nz/services/water-and-wastewater/boil-water-notices) pages provide dcterms.modified metadata. Keep it separate from notices. Require the expected section boundaries to exclude water restrictions, previous notices and FAQs. Only the explicit Tararua current and Mackenzie temporary absence statements verify empty sections. Reject unrecognised content or incomplete pages. The fixtures reproduce trimmed structures with example districts or supplies and dates.

The councils’ general robots.txt rules allow these notices, but Ashburton blocks GPTBot, ClaudeBot and CCBot.
