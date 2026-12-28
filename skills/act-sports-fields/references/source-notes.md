# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/rp3c-4qcq
- Data licence: No dataset-specific licence stated. See SKILL.md.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The ACT inventory uses field audits and handover records. Two sample records from the Australian Capital Territory cover a numbered field and an unnumbered practice net.

The CLI checks the portal count and maximum row update against a single bounded download. The map box applies upstream. Total and latest_data cover that spatial selection before local filters. The latter is flagged stale after 90 days. Each asset retains its own portal timestamp and optional last edit date.

Malformed rows and all occurrences of repeated asset IDs are excluded before local filtering. The note lists IDs or one-based row numbers for that whole download. An empty selection after skips is unverifiable. Even if a row lacks a timestamp, the latest readable timestamp in the download must match the portal maximum. Field ownership, maintainer and lease labels are separate source attributes. Some Education assets have a different maintainer.

Invalid filters or no match in a populated inventory exit 2, access limits 4, network failures 5 and unverifiable data 6.

The ACT data portal’s robots.txt asks for one second between requests.

A verified empty listing exits 0. No fields listed. Access and closures are unknown.

The live count and row replies in `empty.json` used `--bbox 149.0,-35.5,149.001,-35.499`.
