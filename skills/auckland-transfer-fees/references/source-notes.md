# Auckland transfer station schedules

- Primary source: https://environz.co.nz/facilities
- Owner: Enviro NZ Services Ltd
- Declared outbound host: environz.co.nz
- Authentication: none
- Last verified: 2026-12-27
- © Enviro NZ Services Ltd. [Terms](https://environz.co.nz/about/terms-and-conditions) give no identified open licence for fee schedules. Fixtures retain the page structure with substitute values.

Read a single public HTML page for [Patiki Road](https://environz.co.nz/facilities/patiki-road-resource-recovery-centre?filter=resource-recovery-centre),
[Wiri](https://environz.co.nz/facilities/wiri-resource-recovery-centre?filter=resource-recovery-centre),
[Pukekohe](https://environz.co.nz/facilities/pukekohe-resource-recovery-centre?filter=resource-recovery-centre)
or [Constellation Drive](https://environz.co.nz/facilities/constellation-drive-resource-recovery-centre?filter=resource-recovery-centre).
The unrendered shell says Loading. Join the Next.js text chunks as JSON,
select the exact slug and decode its resourceRecoveryContent. Read only the
display name, address and public pricing, exclusions and notes. No JavaScript runs.

Compared the rendered Patiki Road and Wiri tables with the embedded strings.
Next.js doubles leading dollar signs. The pricePerTonne field also holds
per-item and per-weigh prices, so preserve the written unit. Keep rich text
fragments together, including underlined negatives in exclusions. The four
schedules contained 13, 17, 18 and 13 rows respectively on verification.
Reject changes to the verified row counts, absent conditions, future dates or
conflicting schedule dates. Omit isolated invalid fees and both sides of
duplicate labels within a table. Compare normalised labels before dropping
bad amounts or minimums. Skip reversed weight ranges and bands missing a
numeric weight. Report their table row numbers and reasons.
An entirely unreadable table fails the lookup. Flag prices over a year old.

Use scripts/test_contract.py for offline checks and scripts/smoke_test.py for live verification.
