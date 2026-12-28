# Source notes

- Primary source: https://www.data.act.gov.au/d/282t-gecx
- Authentication: none
- Last verified: 2026-12-23

ACT Government publishes these inventories on www.data.act.gov.au. The seven fixture records retain only attributes used by the CLI and the published shapes. See SKILL.md for the source links, terms and attribution.

The CLI checks a separate Socrata count and latest row timestamp against a single download bounded at 1,000 records plus one for overflow detection. Total and latest_data cover the spatial selection before local filters. The inventory is flagged stale after 90 days without a portal update. Asset edit dates may be much older.

Malformed records and repeated IDs are listed under skipped. A partial response can omit matches. An unverifiable result or unknown coverage exits 6, confirmed zero counts exit 0, invalid or unmatched local filters exit 2, access limits 4 and network failures 5.

The ACT data portal’s robots.txt asks for one second between requests.

The live count and row replies in `empty.json` were identical for all three inventories at `--bbox 149.0,-35.5,149.001,-35.499`.
